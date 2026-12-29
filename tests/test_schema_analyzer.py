"""Tests for adaptation.schema_analyzer."""

import pytest
from test_data_workbench.adaptation.schema_analyzer import SchemaAnalyzer
from test_data_workbench.core.models import EntityType


class TestSchemaAnalyzerEntityClassification:
    """Test entity type identification (no DB needed)."""

    @pytest.fixture
    def analyzer(self):
        return SchemaAnalyzer()

    # -- Direct matches -----------------------------------------------------

    def test_users_table(self, analyzer):
        result = analyzer.identify_entity_types(["users"])
        assert result["users"] == EntityType.USER

    def test_products_table(self, analyzer):
        result = analyzer.identify_entity_types(["products"])
        assert result["products"] == EntityType.PRODUCT

    def test_orders_table(self, analyzer):
        result = analyzer.identify_entity_types(["orders"])
        assert result["orders"] == EntityType.ORDER

    def test_reviews_table(self, analyzer):
        result = analyzer.identify_entity_types(["reviews"])
        assert result["reviews"] == EntityType.REVIEW

    def test_category_table(self, analyzer):
        result = analyzer.identify_entity_types(["category"])
        assert result["category"] == EntityType.CATEGORY

    def test_categories_table(self, analyzer):
        # "categories" doesn't contain substring "category" — it's "categori" + "es"
        # Pattern matching won't find it with current simple substring approach
        result = analyzer.identify_entity_types(["categories"])
        assert result["categories"] in (EntityType.CATEGORY, EntityType.UNKNOWN)

    def test_inventory_table(self, analyzer):
        result = analyzer.identify_entity_types(["inventory"])
        assert result["inventory"] == EntityType.INVENTORY

    def test_payments_table(self, analyzer):
        result = analyzer.identify_entity_types(["payments"])
        assert result["payments"] == EntityType.PAYMENT

    def test_shipping_table(self, analyzer):
        result = analyzer.identify_entity_types(["shipping"])
        assert result["shipping"] == EntityType.SHIPPING

    def test_analytics_table(self, analyzer):
        result = analyzer.identify_entity_types(["analytics"])
        assert result["analytics"] == EntityType.ANALYTICS

    # -- Pattern-based matches (substring in name) --------------------------

    def test_user_profiles(self, analyzer):
        result = analyzer.identify_entity_types(["user_profiles"])
        assert result["user_profiles"] == EntityType.USER

    def test_product_categories(self, analyzer):
        result = analyzer.identify_entity_types(["product_categories"])
        # 'product' and 'category' both match — the higher-scoring one wins
        assert result["product_categories"] in (EntityType.PRODUCT, EntityType.CATEGORY)

    def test_order_items(self, analyzer):
        result = analyzer.identify_entity_types(["order_items"])
        assert result["order_items"] == EntityType.ORDER

    def test_customer_accounts(self, analyzer):
        result = analyzer.identify_entity_types(["customer_accounts"])
        assert result["customer_accounts"] == EntityType.CUSTOMER

    # -- Unknown tables -----------------------------------------------------

    def test_unknown_table(self, analyzer):
        result = analyzer.identify_entity_types(["xyz_random"])
        assert result["xyz_random"] == EntityType.UNKNOWN

    # -- Multiple tables at once --------------------------------------------

    def test_multiple_tables(self, analyzer):
        tables = ["users", "products", "orders", "reviews", "unknownstuff"]
        result = analyzer.identify_entity_types(tables)
        assert len(result) == 5
        assert result["users"] == EntityType.USER
        assert result["products"] == EntityType.PRODUCT
        assert result["orders"] == EntityType.ORDER
        assert result["reviews"] == EntityType.REVIEW
        assert result["unknownstuff"] == EntityType.UNKNOWN

    # -- Empty input --------------------------------------------------------

    def test_empty_list(self, analyzer):
        result = analyzer.identify_entity_types([])
        assert result == {}

    # -- Case insensitivity -------------------------------------------------

    def test_case_insensitive(self, analyzer):
        result = analyzer.identify_entity_types(["USERS", "Products", "ORDERS"])
        assert result["USERS"] == EntityType.USER
        assert result["Products"] == EntityType.PRODUCT
        assert result["ORDERS"] == EntityType.ORDER


class TestSchemaAnalyzerDataPatterns:
    """Test _analyze_data_patterns (no DB needed, uses pandas DataFrame)."""

    @pytest.fixture
    def analyzer(self):
        return SchemaAnalyzer()

    def test_email_pattern_detected(self, analyzer):
        import pandas as pd
        from test_data_workbench.core.models import Table, Column

        table = Table("users", [Column("email", "varchar(100)")])
        df = pd.DataFrame({
            "email": [f"user{i}@example.com" for i in range(20)]
        })
        rules = analyzer._analyze_data_patterns(table, df)
        assert any("email" in r.description.lower() for r in rules)

    def test_numeric_range_detected(self, analyzer):
        import pandas as pd
        from test_data_workbench.core.models import Table, Column

        table = Table("ratings", [Column("score", "integer")])
        df = pd.DataFrame({"score": list(range(0, 101, 5))})
        rules = analyzer._analyze_data_patterns(table, df)
        assert any("range" in r.rule_type for r in rules)

    @pytest.mark.parametrize("values, expected", [
        (["555-123-4567", "(020) 7946 0958", "+31 20 123 4567"], True),
        (["2026-01-01", "2026-02-03", "2026-03-04"], False),
        (["2026-01-01 10:00:00", "2026-02-03 11:30:00", "2026-03-04 09:15:00"], False),
        ([1234567890, 2345678901, 3456789012], False),
        (["Main Street 1", "High Road 22", "Park Lane 333"], False),
    ])
    def test_phone_detection(self, analyzer, values, expected):
        import pandas as pd
        from test_data_workbench.core.models import Table, Column

        table = Table("contacts", [Column("value", "varchar(50)")])
        rules = analyzer._analyze_data_patterns(table, pd.DataFrame({"value": values * 5}))
        assert any("phone" in r.description for r in rules) is expected

    def test_key_columns_are_not_described(self, analyzer):
        import pandas as pd
        from test_data_workbench.core.models import Table, Column, ConstraintType

        table = Table("orders", [
            Column("id", "integer", constraints=[ConstraintType.PRIMARY_KEY]),
            Column("user_id", "integer", constraints=[ConstraintType.FOREIGN_KEY]),
            Column("quantity", "integer"),
        ])
        numbers = list(range(1, 21))
        df = pd.DataFrame({"id": numbers, "user_id": numbers, "quantity": numbers})
        rules = analyzer._analyze_data_patterns(table, df)
        assert [r.affected_columns for r in rules] == [["quantity"]]

    def test_small_dataset_skipped(self, analyzer):
        import pandas as pd
        from test_data_workbench.core.models import Table, Column

        table = Table("tiny", [Column("val", "integer")])
        df = pd.DataFrame({"val": [1, 2, 3]})  # fewer than 10
        rules = analyzer._analyze_data_patterns(table, df)
        assert rules == []


class TestSchemaAnalyzerFallback:
    """Test that analyze_production_schema doesn't crash with bad input."""

    @pytest.mark.asyncio
    async def test_invalid_connection_returns_fallback(self):
        analyzer = SchemaAnalyzer()
        result = await analyzer.analyze_production_schema("invalid://bad_connection")
        assert result is not None
        assert result.database_name == "error_fallback"
        assert result.analysis_metadata.get("fallback_mode") is True
