"""Request-scoped Gemini model routing policy."""

from google.genai.errors import APIError


PRIMARY_MODEL = "models/gemini-3.5-flash"
FALLBACK_MODEL = "models/gemini-flash-lite-latest"

FALLBACK_CODES = frozenset({429, 503})


class BudgetExceeded(RuntimeError):
    """No sufficient API request budget remains."""


class ModelsUnavailable(RuntimeError):
    """No eligible model remains for this request."""


class ModelRouter:

    def __init__(
        self,
        max_regeneration=0,
        primary=PRIMARY_MODEL,
        fallback=FALLBACK_MODEL
    ):

        if (
            type(max_regeneration) is not int
            or max_regeneration not in (0, 1)
        ):
            raise ValueError("Invalid regeneration limit")

        if (
            not isinstance(primary, str)
            or not isinstance(fallback, str)
            or not primary.strip()
            or not fallback.strip()
            or primary == fallback
        ):
            raise ValueError("Invalid model configuration")

        self.models = (primary, fallback)
        self.limit = 3 + 2 * max_regeneration
        self.calls = 0
        self.disabled = set()
        self.events = []

    @property
    def remaining(self):
        return self.limit - self.calls

    @property
    def active_model(self):

        for model in self.models:

            if model not in self.disabled:
                return model

        return None

    def invoke(
        self,
        stage,
        operation,
        reserve=0
    ):

        if stage not in {"generation", "review"}:
            raise ValueError("Invalid API stage")

        if type(reserve) is not int or reserve < 0:
            raise ValueError("Invalid reserve")

        while True:

            model = self.active_model

            if model is None:
                raise ModelsUnavailable(
                    "All configured models unavailable"
                )

            if self.remaining <= reserve:
                raise BudgetExceeded(
                    "Insufficient API request budget"
                )

            self.calls += 1

            event = {
                "stage": stage,
                "model": model,
                "attempt": self.calls,
                "status": "STARTED",
                "code": None
            }

            self.events.append(event)

            try:

                result = operation(model)

            except APIError as error:

                code = getattr(error, "code", None)

                event["code"] = (
                    code if type(code) is int else None
                )

                event["status"] = "FAILED"

                if code not in FALLBACK_CODES:
                    raise

                self.disabled.add(model)

                if self.active_model is None:
                    raise

                if self.remaining <= reserve:
                    raise BudgetExceeded(
                        "No budget for model fallback"
                    ) from None

            except Exception:

                event["status"] = "FAILED"
                raise

            else:

                event["status"] = "SUCCESS"

                return result

    def summary(self):

        return {
            "primary_model": self.models[0],
            "fallback_model": self.models[1],
            "active_model": self.active_model,
            "api_calls": self.calls,
            "api_limit": self.limit,
            "remaining": self.remaining,
            "disabled_models": sorted(self.disabled),
            "events": [
                dict(event)
                for event in self.events
            ]
        }
