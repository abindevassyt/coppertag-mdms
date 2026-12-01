import pytest
from django.test import Client


@pytest.mark.django_db
def test_csp_header_present_on_health_check(client: Client):
    response = client.get("/health/")
    assert response.status_code == 200
    assert response.content == b"MDMS OK"
    assert "Content-Security-Policy" in response
    assert "script-src 'none'" in response["Content-Security-Policy"]


def test_csp_header_present_on_404(client: Client):
    response = client.get("/nonexistent-route-xyz/")
    assert response.status_code == 404
    assert "Content-Security-Policy" in response
    assert "script-src 'none'" in response["Content-Security-Policy"]
