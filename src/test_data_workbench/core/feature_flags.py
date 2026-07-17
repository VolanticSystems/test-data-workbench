"""Feature flag system for safe team development."""

from typing import Dict, Set
from dataclasses import dataclass, field


@dataclass
class FeatureFlags:
    """Runtime feature flag management for team safety."""
    
    enabled_features: Set[str] = field(default_factory=lambda: {
        'basic_generation',
        'schema_analysis',
        'simple_fallbacks',
        'validation',
        'templates'
    })
    
    experimental_features: Set[str] = field(default_factory=lambda: {
        'advanced_relationships',
        'ml_pattern_detection',
        'real_time_collaboration',
        'performance_optimization'
    })
    
    disabled_features: Set[str] = field(default_factory=set)
    
    def is_enabled(self, feature: str) -> bool:
        """Check if feature is enabled and not disabled."""
        return (
            feature in self.enabled_features 
            and feature not in self.disabled_features
        )
    
    def enable_experimental(self, feature: str) -> bool:
        """Safely enable experimental feature."""
        if feature in self.experimental_features:
            self.enabled_features.add(feature)
            self.disabled_features.discard(feature)
            return True
        return False
    
    def disable_feature(self, feature: str) -> None:
        """Disable feature for safety."""
        self.disabled_features.add(feature)
        self.enabled_features.discard(feature)
    
    def get_safe_features(self) -> Set[str]:
        """Get all safe, enabled features."""
        return self.enabled_features - self.disabled_features
    
    @classmethod
    def safe_mode(cls) -> 'FeatureFlags':
        """Create instance with only safest features enabled."""
        return cls(
            enabled_features={
                'basic_generation',
                'simple_fallbacks',
                'validation'
            }
        )