"""Vendor-neutral voice provider adapters."""

from .base import VoiceProviderAdapter
from .callkaro import CallKaroAdapter
from .local_sim import LocalSimAdapter

__all__ = ["CallKaroAdapter", "LocalSimAdapter", "VoiceProviderAdapter"]
