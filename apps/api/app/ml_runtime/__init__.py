"""Model artifact loading, inference, and SHAP adapters."""

from app.ml_runtime.loader import (
    LoadedModelBundle,
    ManifestVerificationError,
    ModelRuntimeError,
    ModelUnavailableError,
    ModelVersionMismatchError,
    load_model_bundle,
    read_current_pointer,
)
from app.ml_runtime.predictor import ModelPredictor, predict
from app.ml_runtime.shap_service import ShapService, full_explanation, top_factors

__all__ = [
    "LoadedModelBundle",
    "ManifestVerificationError",
    "ModelPredictor",
    "ModelRuntimeError",
    "ModelUnavailableError",
    "ModelVersionMismatchError",
    "ShapService",
    "full_explanation",
    "load_model_bundle",
    "predict",
    "read_current_pointer",
    "top_factors",
]
