from _lib.auth import require_auth
from _lib.models import (
    archive_deal,
    create_deal,
    get_deal,
    get_stage,
    list_deals as list_deals_model,
    list_pipelines_with_stages,
    move_deal_stage,
    update_deal,
)


def list_deals(self):
    if not require_auth(self):
        return
    self._send_json(200, {"deals": list_deals_model()})


def get(self):
    if not require_auth(self):
        return
    deal_id = self._query().get("id", [""])[0]
    deal = get_deal(deal_id)
    if not deal:
        self._send_json(404, {"error": "deal not found"})
        return
    self._send_json(200, {"deal": deal})


def create(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    name = (body.get("name") or "").strip()
    if not name:
        self._send_json(400, {"error": "name is required"})
        return

    pipeline_id = body.get("pipeline_id")
    stage_id = body.get("stage_id")
    if not pipeline_id or not stage_id:
        pipelines = list_pipelines_with_stages()
        if pipeline_id:
            pipeline = next((p for p in pipelines if p["id"] == pipeline_id), None)
        else:
            pipeline = next((p for p in pipelines if p["is_default"]), pipelines[0] if pipelines else None)
        if not pipeline or not pipeline["stages"]:
            self._send_json(500, {"error": "No pipeline configured. Run migrations/002_seed.sql."})
            return
        pipeline_id = pipeline_id or pipeline["id"]
        stage_id = stage_id or pipeline["stages"][0]["id"]

    deal = create_deal(
        name=name,
        company_id=body.get("company_id"),
        primary_contact_id=body.get("primary_contact_id"),
        pipeline_id=pipeline_id,
        stage_id=stage_id,
        amount=body.get("amount"),
        close_date=body.get("close_date"),
        custom_properties=body.get("custom_properties"),
        user_id=self.user["user_id"],
        owner_id=body.get("owner_id"),
    )
    self._send_json(201, {"deal": deal})


def update(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    deal_id = body.get("id")
    if not deal_id:
        self._send_json(400, {"error": "id is required"})
        return
    deal = update_deal(
        deal_id,
        name=body.get("name"),
        company_id=body.get("company_id"),
        primary_contact_id=body.get("primary_contact_id"),
        amount=body.get("amount"),
        close_date=body.get("close_date"),
        custom_properties=body.get("custom_properties"),
        owner_id=body.get("owner_id"),
        user_id=self.user["user_id"],
    )
    if not deal:
        self._send_json(404, {"error": "deal not found"})
        return
    self._send_json(200, {"deal": deal})


def move_stage(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    deal_id = body.get("id")
    stage_id = body.get("stage_id")
    if not deal_id or not stage_id:
        self._send_json(400, {"error": "id and stage_id are required"})
        return
    if not get_stage(stage_id):
        self._send_json(400, {"error": "stage not found"})
        return
    deal = move_deal_stage(deal_id, stage_id, self.user["user_id"])
    if not deal:
        self._send_json(404, {"error": "deal not found"})
        return
    self._send_json(200, {"deal": deal})


def archive(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    deal = archive_deal(body.get("id"), self.user["user_id"])
    if not deal:
        self._send_json(404, {"error": "deal not found"})
        return
    self._send_json(200, {"deal": deal})
