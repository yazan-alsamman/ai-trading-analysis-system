"""Plan MOMENTUM_FILTER_MODEL_PLAN.md: the momentum filter on MODEL trades only."""
from ..settings import PKG
from .momentum_filter import main

if __name__ == "__main__":
    main(PKG / "plans" / "MOMENTUM_FILTER_MODEL_PLAN.md", "MOMENTUM_FILTER_MODEL", only=["MODEL"], prefix="MOD_")
