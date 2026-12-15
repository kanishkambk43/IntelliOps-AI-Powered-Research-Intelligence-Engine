import time
import asyncio
import logging
from app.core.provider_health import provider_health
from google import genai
from google.genai import types, errors
from groq import AsyncGroq
from app.core.circuit_breaker import CircuitBreaker

from app.core.config import settings

logger = logging.getLogger(__name__)
gemini_circuit = CircuitBreaker(
    failure_threshold=settings.GEMINI_FAILURE_THRESHOLD,
    recovery_timeout=settings.GEMINI_RECOVERY_TIMEOUT
)

# 1. Primary LLM: Gemini
async def call_gemini(
    prompt: str,
    timeout_seconds: float = 10.0,
    max_attempts: int = 2
) -> str | None:

    if not settings.GEMINI_API_KEY:
        logger.warning("Gemini API key is missing.")
        return None

    for attempt in range(max_attempts):

        try:
            client = genai.Client(
                api_key=settings.GEMINI_API_KEY,
                http_options=types.HttpOptions(
                    retry_options=types.HttpRetryOptions(
                        attempts=1
                    )
                )
            )

            async with client.aio as async_client:

                response = await asyncio.wait_for(
                    async_client.models.generate_content(
                        model=settings.GEMINI_MODEL,
                        contents=prompt
                    ),
                    timeout=timeout_seconds
                )

            content = (response.text or "").strip()

            if content:
                return content

            logger.warning("Gemini returned an empty response.")

        except asyncio.TimeoutError:

            logger.warning(
                "Gemini attempt %s timed out.",
                attempt + 1
            )

        except errors.APIError as e:

            logger.warning(
                "Gemini attempt %s failed: %s",
                attempt + 1,
                e
            )

            if e.code not in (408, 429, 500, 502, 503, 504):
                return None

        except Exception as e:

            logger.warning("Gemini error: %s", e)
            return None

        if attempt < max_attempts - 1:

            delay = 2 ** attempt

            logger.warning(
                "Retrying Gemini after %s seconds.",
                delay
            )

            await asyncio.sleep(delay)

    return None


# 2. Secondary LLM: Groq
async def call_groq(
    prompt: str,
    timeout_seconds: float = 15.0
) -> str | None:

    if not settings.GROQ_API_KEY:
        logger.warning("Groq API key is missing.")
        return None

    try:

        async with AsyncGroq(
            api_key=settings.GROQ_API_KEY,
            timeout=timeout_seconds,
            max_retries=0
        ) as client:

            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=settings.GROQ_MODEL,
                    messages=[
                        {
                            "role": "user",
                            "content": prompt
                        }
                    ],
                    temperature=0.2,
                    max_completion_tokens=4096
                ),
                timeout=timeout_seconds
            )

            content = response.choices[0].message.content

            if content and content.strip():
                return content.strip()

            logger.warning("Groq returned an empty response.")
            return None

    except asyncio.TimeoutError:

        logger.warning("Groq request timed out.")
        return None

    except Exception as e:

        logger.warning("Groq API error: %s", e)
        return None

async def track_provider_call( #To automatically collect performance statistics.
    provider: str,
    operation,
    **kwargs
) -> str | None:

    start_time = time.perf_counter()

    try:

        result = await operation(**kwargs)

        latency = time.perf_counter() - start_time

        if result and result.strip():

            provider_health.record_success(
                provider,
                latency
            )
            logger.info(
    "LLM provider=%s status=success",
    provider
          )

        else:

            provider_health.record_failure(
                provider,
                latency
            )

        return result

    except asyncio.CancelledError:

        provider_health.record_cancellation(provider)
        logger.warning(
    "LLM provider=%s status=cancelled",
    provider
       )

        raise

    except Exception:

        latency = time.perf_counter() - start_time

        provider_health.record_failure(
            provider,
            latency
        )
        logger.warning(
    "LLM provider=%s status=failed",
    provider
       )

        raise
# 3. Automatic LLM Fallback Manager
async def generate_with_fallback(
    prompt: str,
    timeout_seconds: float = 10.0,
    max_attempts: int = 2,
    fallback_timeout: float = 15.0
) -> str | None:

    generation = gemini_circuit.allow_request()

    if generation is not None:

        logger.info(
            "Calling Gemini. Circuit state: %s",
            gemini_circuit.state.value
        )

        try:

            result = await track_provider_call(
                provider="gemini",
                operation=call_gemini,
                prompt=prompt,
                timeout_seconds=timeout_seconds,
                max_attempts=max_attempts
            )

        except asyncio.CancelledError:

            gemini_circuit.cancel_request(generation)

            raise

        except Exception:

            gemini_circuit.record_failure(generation)

            logger.exception("Unexpected Gemini error")

            result = None

        else:

            if result:

                gemini_circuit.record_success(generation)

                logger.info("Gemini succeeded.")

                return result

            gemini_circuit.record_failure(generation)

        logger.warning(
            "Gemini failed. Circuit state: %s",
            gemini_circuit.state.value
        )

    else:

        logger.warning(
            "Gemini circuit is %s. Skipping Gemini.",
            gemini_circuit.state.value
        )

    logger.info("Switching to Groq.")

    try:

        result = await track_provider_call(
            provider="groq",
            operation=call_groq,
            prompt=prompt,
            timeout_seconds=fallback_timeout
        )

    except Exception:

        logger.exception("Unexpected Groq error")

        return None

    if result:

        logger.info("Groq succeeded.")

        return result

    logger.error("All available LLM providers failed.")

    return None