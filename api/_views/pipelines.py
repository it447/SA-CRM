from _lib.auth import require_auth
from _lib.models import (
    archive_pipeline_stage,
    count_active_deals_in_stage,
    create_pipeline as create_pipeline_model,
    create_pipeline_stage,
    get_stage,
    list_pipelines_with_stages,
    update_pipeline_stage,
)


def list_pipelines(self):
    if not require_auth(self):
        return
    self._send_json(200, {"pipelines": list_pipelines_with_stages()})


def create_pipeline(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    name = (body.get("name") or "").strip()
    if not name:
        self._send_json(400, {"error": "name is required"})
        return
    pipeline = create_pipeline_model(name, self.user["user_id"])
    self._send_json(201, {"pipeline": pipeline})


def create_stage(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    pipeline_id = body.get("pipeline_id")
    name = (body.get("name") or "").strip()
    if not pipeline_id or not name:
        self._send_json(400, {"error": "pipeline_id and name are required"})
        return
    stage = create_pipeline_stage(pipeline_id, name)
    self._send_json(201, {"stage": stage})


def update_stage(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    stage_id = body.get("id")
    if not stage_id:
        self._send_json(400, {"error": "id is required"})
        return
    stage = update_pipeline_stage(
        stage_id,
        name=body.get("name"),
        is_won=body.get("is_won"),
        is_lost=body.get("is_lost"),
    )
    if not stage:
        self._send_json(404, {"error": "stage not found"})
        return
    self._send_json(200, {"stage": stage})


def archive_stage(self):
    if not require_auth(self):
        return
    body = self._read_json_body()
    stage_id = body.get("id")
    if not get_stage(stage_id):
        self._send_json(404, {"error": "stage not found"})
        return
    if count_active_deals_in_stage(stage_id) > 0:
        self._send_json(400, {"error": "This stage still has active deals in it. Move or archive those deals first."})
        return
    stage = archive_pipeline_stage(stage_id)
    self._send_json(200, {"stage": stage})
