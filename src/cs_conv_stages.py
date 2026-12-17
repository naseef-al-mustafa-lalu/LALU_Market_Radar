"""Customer Success preview: ONE read-only HubSpot read of the Conversion (CS) pipeline's stage definitions (sales portal), kept in the private kv_state row 'cs_conv_stage_order'.

    python -m src.cs_conv_stages        (GitHub: Dashboard sync with conv_stages = 1)

Used only until the sync itself stores the order (labels.conv_stage_order, every run); the preview build uses it when the stored snapshot does not have it yet.
Only one GET of /crm/v3/pipelines/deals goes through the guarded read-only client; nothing is written to HubSpot, to the snapshot or to a dashboard. The log holds a count only."""
import json
import os
from datetime import datetime, timezone

from .common import Rest, need_env


def main():
    need_env("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "HUBSPOT_TOKEN")
    from .cs.props import GuardedHub, ReadOnlyHub
    from .cs.pull import conv_pipeline
    from .hubspot_sync import Hub
    sales = GuardedHub(ReadOnlyHub(Hub(os.environ["HUBSPOT_TOKEN"])), "sales")
    _, _, _, order = conv_pipeline(sales)
    rest = Rest(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"])
    rest.upsert("kv_state", [{"key": "cs_conv_stage_order", "value": {"order": order, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}}], "key")
    print(json.dumps({"stages_read": len(order)}))


if __name__ == "__main__":
    main()
