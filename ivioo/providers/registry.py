from __future__ import annotations

from typing import Callable

from ivioo.providers.base import ModelProvider, ProviderError

# provider name -> factory(api_key | None) -> provider
Factory = Callable[[str | None], ModelProvider]


class ProviderRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, Factory] = {}

    def register(self, name: str, factory: Factory) -> None:
        self._factories[name] = factory

    def get(self, name: str, api_key: str | None = None) -> ModelProvider:
        if name not in self._factories:
            raise ProviderError(f"provider {name!r} is not available")
        return self._factories[name](api_key)


def default_registry() -> ProviderRegistry:
    from ivioo.providers.anthropic_provider import AnthropicProvider

    r = ProviderRegistry()
    r.register("anthropic", lambda key: AnthropicProvider(api_key=key))
    return r
