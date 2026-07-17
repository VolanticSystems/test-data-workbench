"""Fallback demonstration system ensuring successful presentation regardless of feature completion."""

import json
import time
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
from pathlib import Path

from .models import DemoScenario, DemoStatus, SchemaInfo
from .defensive_manager import DefensiveGeneratorManager
from .feature_flags import FeatureFlags


@dataclass
class DemoFeature:
    """Individual demo feature with status tracking."""
    name: str
    description: str
    required_components: List[str]
    fallback_available: bool
    status: str  # "ready", "partial", "broken", "untested"
    test_results: Dict[str, Any]
    demo_data: Optional[Dict[str, Any]] = None


class DemoCoordinator:
    """Ensure successful demonstration regardless of feature completion."""
    
    def __init__(self, feature_flags: Optional[FeatureFlags] = None):
        self.feature_flags = feature_flags or FeatureFlags.safe_mode()
        self.demo_features: Dict[str, DemoFeature] = {}
        self.fallback_scenarios: List[DemoScenario] = []
        
        # Initialize core demo features
        self._initialize_core_features()
    
    def _initialize_core_features(self):
        """Initialize the core demonstration features."""
        
        # Core features that should always work
        self.demo_features = {
            "schema_analysis": DemoFeature(
                name="Schema Analysis",
                description="Analyze unknown database in real-time",
                required_components=["SchemaAnalyzer", "database_connection"],
                fallback_available=True,
                status="untested",
                test_results={}
            ),
            
            "generator_creation": DemoFeature(
                name="Generator Creation", 
                description="Auto-create Python generators from schema",
                required_components=["GeneratorFactory", "template_system"],
                fallback_available=True,
                status="untested",
                test_results={}
            ),
            
            "rapid_deployment": DemoFeature(
                name="90-Second Deployment",
                description="Complete deployment in under 90 seconds",
                required_components=["RapidAdapter", "all_systems"],
                fallback_available=True,
                status="untested",
                test_results={}
            ),
            
            "team_templates": DemoFeature(
                name="Team Templates",
                description="Safe contribution templates for all skill levels",
                required_components=["TeamTemplateGenerator"],
                fallback_available=True,
                status="untested",
                test_results={}
            ),
            
            "defensive_fallbacks": DemoFeature(
                name="Defensive Fallbacks",
                description="System resilience with automatic fallbacks",
                required_components=["DefensiveGeneratorManager"],
                fallback_available=False,  # This IS the fallback
                status="untested",
                test_results={}
            ),
            
            "live_api": DemoFeature(
                name="Live API Demo",
                description="Interactive API demonstration",
                required_components=["FastAPI", "endpoints"],
                fallback_available=True,
                status="untested",
                test_results={}
            )
        }
    
    def prepare_fallback_demos(self) -> List[DemoScenario]:
        """Create multiple demo paths based on working features."""
        
        # Test all features first
        self._test_all_features()
        
        scenarios = []
        
        # Scenario 1: Full Feature Demo (if everything works)
        if self._all_features_ready():
            scenarios.append(DemoScenario(
                name="Full V4 Showcase",
                description="Complete demonstration of all V4 features",
                required_features=list(self.demo_features.keys()),
                fallback_features=[],
                demo_data=self._create_full_demo_data(),
                success_criteria=[
                    "Schema analysis completes < 30s",
                    "Generators created automatically", 
                    "Team templates generated",
                    "API responds correctly",
                    "Fallbacks demonstrate resilience"
                ]
            ))
        
        # Scenario 2: Core Features Demo (essential features only)
        core_features = ["schema_analysis", "generator_creation", "defensive_fallbacks"]
        if all(self.demo_features[f].status == "ready" for f in core_features):
            scenarios.append(DemoScenario(
                name="Core Features Demo",
                description="Essential V4 capabilities demonstration",
                required_features=core_features,
                fallback_features=["team_templates", "live_api"],
                demo_data=self._create_core_demo_data(),
                success_criteria=[
                    "Schema analysis works",
                    "Basic generators created",
                    "Fallbacks demonstrate safety"
                ]
            ))
        
        # Scenario 3: Concept Demo (basic functionality)
        concept_features = ["schema_analysis", "defensive_fallbacks"]
        if any(self.demo_features[f].status == "ready" for f in concept_features):
            scenarios.append(DemoScenario(
                name="Concept Demonstration",
                description="V4 concept and architecture showcase",
                required_features=[f for f in concept_features if self.demo_features[f].status == "ready"],
                fallback_features=[f for f in self.demo_features.keys() if f not in concept_features],
                demo_data=self._create_concept_demo_data(),
                success_criteria=[
                    "Concept is clearly explained",
                    "At least one feature works",
                    "Architecture is demonstrated"
                ]
            ))
        
        # Scenario 4: Emergency Fallback (presentation only)
        scenarios.append(DemoScenario(
            name="Emergency Presentation",
            description="Architecture and code walkthrough (no live demo)",
            required_features=[],
            fallback_features=list(self.demo_features.keys()),
            demo_data=self._create_emergency_demo_data(),
            success_criteria=[
                "Code architecture explained",
                "Features demonstrated via slides/code",
                "Team process showcased"
            ]
        ))
        
        self.fallback_scenarios = scenarios
        return scenarios
    
    def validate_demo_readiness(self) -> DemoStatus:
        """Check which features are ready for presentation."""
        
        # Test features if not already tested
        for feature in self.demo_features.values():
            if feature.status == "untested":
                self._test_feature(feature)
        
        # Find best available scenario
        ready_scenarios = []
        blocked_scenarios = []
        
        for scenario in self.fallback_scenarios:
            if self._scenario_ready(scenario):
                ready_scenarios.append(scenario)
            else:
                blocked_scenarios.append(scenario)
        
        # Determine fallback plan
        fallback_plan = None
        if ready_scenarios:
            # Use the most feature-complete ready scenario
            fallback_plan = max(ready_scenarios, key=lambda s: len(s.required_features))
        elif self.fallback_scenarios:
            # Use emergency scenario
            fallback_plan = self.fallback_scenarios[-1]  # Emergency is always last
        
        # Calculate confidence score
        ready_features = sum(1 for f in self.demo_features.values() if f.status == "ready")
        total_features = len(self.demo_features)
        confidence_score = ready_features / total_features if total_features > 0 else 0
        
        return DemoStatus(
            ready_scenarios=ready_scenarios,
            blocked_scenarios=blocked_scenarios,
            fallback_plan=fallback_plan,
            confidence_score=confidence_score
        )
    
    def _test_all_features(self):
        """Test all demo features for readiness."""
        
        for feature_name, feature in self.demo_features.items():
            if feature.status == "untested":
                self._test_feature(feature)
    
    def _test_feature(self, feature: DemoFeature):
        """Test individual feature readiness."""
        
        test_results = {}
        
        try:
            if feature.name == "Schema Analysis":
                test_results = self._test_schema_analysis()
            elif feature.name == "Generator Creation":
                test_results = self._test_generator_creation()
            elif feature.name == "90-Second Deployment":
                test_results = self._test_rapid_deployment()
            elif feature.name == "Team Templates":
                test_results = self._test_team_templates()
            elif feature.name == "Defensive Fallbacks":
                test_results = self._test_defensive_fallbacks()
            elif feature.name == "Live API Demo":
                test_results = self._test_live_api()
            else:
                test_results = {"status": "unknown", "message": "No test implemented"}
            
            feature.test_results = test_results
            
            # Determine feature status
            if test_results.get("status") == "success":
                feature.status = "ready"
            elif test_results.get("status") == "partial":
                feature.status = "partial"
            else:
                feature.status = "broken" if not feature.fallback_available else "partial"
                
        except Exception as e:
            feature.status = "broken" if not feature.fallback_available else "partial"
            feature.test_results = {"status": "error", "message": str(e)}
    
    def _test_schema_analysis(self) -> Dict[str, Any]:
        """Test schema analysis functionality."""
        
        try:
            from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer
            
            # Test with demo connection
            analyzer = SchemaAnalyzer()
            
            # Quick capability test (not full analysis)
            entity_types = analyzer.identify_entity_types(["users", "products", "orders"])
            
            if len(entity_types) == 3:
                return {
                    "status": "success",
                    "message": "Schema analysis ready",
                    "demo_data": {"entity_types": len(entity_types)}
                }
            else:
                return {"status": "partial", "message": "Schema analysis partially working"}
                
        except ImportError:
            return {"status": "broken", "message": "Schema analyzer not available"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def _test_generator_creation(self) -> Dict[str, Any]:
        """Test generator creation functionality."""
        
        try:
            from test_data_workbench.adaptation.generator_factory import GeneratorFactory
            from test_data_workbench.core.models import Table, Column, EntityType
            
            # Create test table
            columns = [Column("id", "integer"), Column("name", "varchar(50)")]
            test_table = Table("test_users", columns, entity_type=EntityType.USER)
            
            factory = GeneratorFactory()
            generator_code = factory._create_user_generator(test_table, None)
            
            if generator_code and "class" in generator_code:
                return {
                    "status": "success", 
                    "message": "Generator creation ready",
                    "demo_data": {"generator_length": len(generator_code)}
                }
            else:
                return {"status": "partial", "message": "Generator creation partially working"}
                
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def _test_rapid_deployment(self) -> Dict[str, Any]:
        """Test rapid deployment timing."""
        
        try:
            from test_data_workbench.adaptation.rapid_deployment import RapidAdapter
            
            # Just test instantiation and basic methods
            adapter = RapidAdapter()
            
            # Test demo schema creation (fast test)
            start_time = time.time()
            demo_schema = adapter._create_demo_schema()
            duration = time.time() - start_time
            
            if demo_schema and duration < 5:  # Should be very fast
                return {
                    "status": "success",
                    "message": "Rapid deployment ready", 
                    "demo_data": {"test_duration": duration}
                }
            else:
                return {"status": "partial", "message": "Rapid deployment slow"}
                
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def _test_team_templates(self) -> Dict[str, Any]:
        """Test team template generation."""
        
        try:
            from test_data_workbench.core.template_generator import TeamTemplateGenerator
            
            generator = TeamTemplateGenerator()
            template = generator.create_generator_template("user", skill_level="beginner")
            
            if template and "class" in template:
                return {
                    "status": "success",
                    "message": "Team templates ready",
                    "demo_data": {"template_length": len(template)}
                }
            else:
                return {"status": "partial", "message": "Template generation incomplete"}
                
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def _test_defensive_fallbacks(self) -> Dict[str, Any]:
        """Test defensive system."""
        
        try:
            from test_data_workbench.core.defensive_manager import DefensiveGeneratorManager
            
            manager = DefensiveGeneratorManager()
            result = manager.generate_safely("unknown_entity", 1)
            
            if result.success:
                return {
                    "status": "success",
                    "message": "Defensive fallbacks ready",
                    "demo_data": {"fallback_test": "passed"}
                }
            else:
                return {"status": "error", "message": "Fallback system failed"}
                
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def _test_live_api(self) -> Dict[str, Any]:
        """Test API availability."""
        
        try:
            # Just test imports and basic instantiation
            from test_data_workbench.api.main import app
            from fastapi.testclient import TestClient
            
            client = TestClient(app)
            response = client.get("/")
            
            if response.status_code == 200:
                return {
                    "status": "success",
                    "message": "API ready for live demo",
                    "demo_data": {"api_status": "operational"}
                }
            else:
                return {"status": "partial", "message": f"API responding with status {response.status_code}"}
                
        except ImportError:
            return {"status": "broken", "message": "API dependencies not available"}
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def _all_features_ready(self) -> bool:
        """Check if all features are ready."""
        return all(feature.status == "ready" for feature in self.demo_features.values())
    
    def _scenario_ready(self, scenario: DemoScenario) -> bool:
        """Check if scenario requirements are met."""
        return all(
            self.demo_features[feature_name].status == "ready" 
            for feature_name in scenario.required_features
        )
    
    def _create_full_demo_data(self) -> Dict[str, Any]:
        """Create demo data for full feature showcase."""
        return {
            "demo_database": "ecommerce_production_sample",
            "expected_tables": ["users", "products", "orders", "reviews"],
            "target_time": 90,
            "team_size": 5,
            "skill_levels": ["beginner", "intermediate", "advanced"]
        }
    
    def _create_core_demo_data(self) -> Dict[str, Any]:
        """Create demo data for core features."""
        return {
            "demo_database": "minimal_ecommerce",
            "expected_tables": ["users", "products", "orders"],
            "focus": "core_functionality"
        }
    
    def _create_concept_demo_data(self) -> Dict[str, Any]:
        """Create demo data for concept demonstration."""
        return {
            "presentation_mode": True,
            "focus": "architecture_and_approach",
            "code_examples": True
        }
    
    def _create_emergency_demo_data(self) -> Dict[str, Any]:
        """Create demo data for emergency presentation."""
        return {
            "presentation_only": True,
            "slides": True,
            "code_walkthrough": True,
            "no_live_demo": True
        }
    
    def get_demo_report(self) -> Dict[str, Any]:
        """Get comprehensive demo readiness report."""
        
        status = self.validate_demo_readiness()
        
        return {
            "timestamp": time.time(),
            "overall_readiness": status.confidence_score,
            "recommended_scenario": status.fallback_plan.name if status.fallback_plan else "None",
            "feature_status": {
                name: {
                    "status": feature.status,
                    "description": feature.description,
                    "test_results": feature.test_results
                }
                for name, feature in self.demo_features.items()
            },
            "available_scenarios": [
                {
                    "name": scenario.name,
                    "description": scenario.description,
                    "ready": scenario in status.ready_scenarios
                }
                for scenario in self.fallback_scenarios
            ],
            "recommendations": self._generate_recommendations(status)
        }
    
    def _generate_recommendations(self, status: DemoStatus) -> List[str]:
        """Generate recommendations for demo preparation."""
        
        recommendations = []
        
        if status.confidence_score >= 0.8:
            recommendations.append("🎉 Excellent! Go for the full feature demo")
        elif status.confidence_score >= 0.6:
            recommendations.append("👍 Good readiness - use core features scenario")  
        elif status.confidence_score >= 0.4:
            recommendations.append("⚠️ Limited features ready - use concept demo")
        else:
            recommendations.append("🆘 Use emergency presentation mode")
        
        # Feature-specific recommendations
        broken_features = [
            name for name, feature in self.demo_features.items()
            if feature.status == "broken"
        ]
        
        if broken_features:
            recommendations.append(f"🔧 Fix these features if time permits: {', '.join(broken_features)}")
        
        if status.fallback_plan:
            recommendations.append(f"📋 Fallback plan ready: {status.fallback_plan.name}")
        
        recommendations.append("🧪 Test your chosen scenario before presenting")
        
        return recommendations
    
    def export_demo_plan(self, output_file: Path):
        """Export demo plan to file for team coordination."""
        
        report = self.get_demo_report()
        
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        return output_file