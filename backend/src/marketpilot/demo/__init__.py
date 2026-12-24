"""Fictional BrewNest Coffee Demo Mode data and offline fixtures."""

from marketpilot.demo.brewnest_data import (
    BREWNEST_SEED_KEY,
    create_brewnest_mock_fixtures,
    create_demo_tenant_context,
    get_brewnest_profile,
    get_default_brewnest_campaign_request,
)
from marketpilot.demo.workflow_b_seo import (
    BREWNEST_SEO_SEED_KEY,
    SeoKeywordCluster,
    WorkflowBSeoKeywordFixture,
    create_brewnest_seo_mock_fixtures,
    get_brewnest_seo_campaign_request,
    get_brewnest_seo_keyword_fixture,
)

__all__ = [
    "BREWNEST_SEED_KEY",
    "BREWNEST_SEO_SEED_KEY",
    "SeoKeywordCluster",
    "WorkflowBSeoKeywordFixture",
    "create_brewnest_mock_fixtures",
    "create_brewnest_seo_mock_fixtures",
    "create_demo_tenant_context",
    "get_brewnest_profile",
    "get_brewnest_seo_campaign_request",
    "get_brewnest_seo_keyword_fixture",
    "get_default_brewnest_campaign_request",
]
