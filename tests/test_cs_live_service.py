"""Live Service? (live_service on the Service) decides what the PuM by product counts."""
import pandas as pd

from src.cs import figures


def test_live_service_property_is_the_source_of_truth_for_the_pum_services():
    base = {"Commercial Model": "eMR+ Freemium", "stage": "Freemium Inactive", "live": True, "pls": 1000.0, "cpls": None}
    s = pd.DataFrame([{**base, "Company ID": "c", "live_svc": True}, {**base, "Company ID": "d", "live_svc": False}, {**base, "Company ID": "e", "live_svc": False}])
    p = figures.pum(s)
    assert p["companies"] == 1 and p["total"] == 1000            # only the service with Live Service? = true, at any stage (the stage rule 'live' is true for all three)
    no_flag = s.drop(columns=["live_svc"])
    assert figures.pum(no_flag)["companies"] == 3                 # an export without the property falls back to the stage rule
