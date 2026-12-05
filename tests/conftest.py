"""
Pytest shared fixtures.

Provides reusable test components
across the test suite.
"""

import pytest


from src.api.rate_limit import reset_rate_limit_store
from src.core.interfaces.response import IntelligenceResponse


@pytest.fixture(autouse=True)
def _reset_rate_limit_store():
    """Reset the in-memory rate-limit counters before every test.

    The limiter store is process-global (V1.30 #175); without this,
    one test could consume another test's quota.
    """
    reset_rate_limit_store()


@pytest.fixture
def sample_intelligence_response():

    return IntelligenceResponse(
        answer="Test response", source="test", confidence=1.0, metadata={"test": True}
    )
