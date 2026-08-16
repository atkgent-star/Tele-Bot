from pydantic import BaseModel, Field
import json
import os

class GlobalGene(BaseModel):
    """
    Global Gene Contract - Source of Truth for all risk and statistical parameters
    """
    # Tier-A: Capital Allocation
    kelly_fraction: float = Field(default=0.25, ge=0.05, le=0.40, description="Fraction of Kelly to bet")
    max_stream_cap: float = Field(default=0.08, ge=0.03, le=0.12, description="Max portion of capital for a single stream")
    cutloss_threshold: float = Field(default=-0.20, ge=-0.50, le=0.0, description="Drawdown % before cutting stake in half")

    # Tier-B: Statistical Signal
    gan_threshold: int = Field(default=25, ge=10, le=35, description="Number of days before a number is considered GAN")
    hot_window: int = Field(default=7, ge=3, le=14, description="Days to look back for hot numbers")
    w_freq: float = Field(default=0.20, ge=0.05, le=0.50, description="Weight for frequency signal")
    w_hot: float = Field(default=0.15, ge=0.05, le=0.40, description="Weight for hot numbers signal")
    w_gan: float = Field(default=0.15, ge=0.0, le=0.30, description="Weight for gan numbers signal")
    w_pairs: float = Field(default=0.10, ge=0.0, le=0.30, description="Weight for pairs signal")
    w_headtail: float = Field(default=0.10, ge=0.0, le=0.20, description="Weight for head/tail signal")
    w_streak: float = Field(default=0.10, ge=0.0, le=0.30, description="Weight for streak signal")
    weight_stat: float = Field(default=0.8, ge=0.5, le=1.0, description="Blend ratio for Statistical vs Astro")

    # Tier-C: Feature Lookback (FROZEN at runtime)
    use_feat_7d: bool = Field(default=True, description="Whether to include 7d rolling features")
    use_feat_30d: bool = Field(default=True, description="Whether to include 30d rolling features")

    # Tier-D: Sprint 49 Dynamic Sizing & Regime Vectors
    top_k_pairs: int = Field(default=2, ge=1, le=10, description="Base top-K pairs for Combo streams")
    alpha_w1: float = Field(default=0.5, ge=0.0, le=2.0, description="Wasserstein sensitivity for dynamic sizing")
    beta_entropy: float = Field(default=0.5, ge=0.0, le=2.0, description="Entropy sensitivity for dynamic sizing")
    selective_gate_threshold: float = Field(default=0.30, ge=0.05, le=0.60, description="Confidence threshold to pass selective gate")

    @classmethod
    def default(cls) -> "GlobalGene":
        """Returns the fallback hardcoded gene if no champion exists."""
        return cls()

    @classmethod
    def load_champion(cls, filepath: str = "cache/champion_gene.json") -> "GlobalGene":
        """Loads the champion gene from disk, or returns default if not found."""
        if os.path.exists(filepath):
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                
                # Check if it's the wrapped version: {"version": "v1", "gene": {...}}
                gene_data = data.get("gene", data)
                return cls(**gene_data)
            except Exception as e:
                import logging
                logging.getLogger(__name__).warning(f"Error loading champion gene from {filepath}: {e}. Using default.")
        
        return cls.default()

    def save_champion(self, validation_pnl: float, holdout_pnl: float, filepath: str = "cache/champion_gene.json", version: str = "v1"):
        """Saves the current gene as the champion."""
        from datetime import datetime
        data = {
            "version": version,
            "generated_at": datetime.now().isoformat(),
            "gene": self.model_dump(),
            "validation_pnl": validation_pnl,
            "holdout_pnl": holdout_pnl
        }
        
        # Ensure directory exists
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
