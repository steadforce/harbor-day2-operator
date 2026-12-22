"""Tests for the registry sync (harbor_day2_operator/registries.py)."""

import asyncio
import logging
from types import SimpleNamespace

from harbor_day2_operator.registries import (
    to_registry_update,
    update_or_create_registries,
)

LOGGER = logging.getLogger("test")

TARGET = {
    "name": "docker.io",
    "url": "https://index.docker.io/v1/",
    "type": "docker-registry",
    "description": "Docker Hub registry.",
    "credential": {
        "access_key": "user",
        "access_secret": "new-secret",
        "type": "basic",
    },
}


class FakeClient:
    """Records the calls of the operator."""

    def __init__(self):
        self.calls = []

    async def update_registry(self, id, registry):
        self.calls.append(("update_registry", id, registry))

    async def create_registry(self, registry):
        self.calls.append(("create_registry", registry))

    async def get_projects(self, query=None, **kwargs):
        self.calls.append(("get_projects", query))
        return [SimpleNamespace(project_id=7)]

    async def delete_project(self, project_name_or_id):
        self.calls.append(("delete_project", project_name_or_id))

    async def delete_registry(self, id):
        self.calls.append(("delete_registry", id))


def sync(client, targets, current):
    asyncio.run(update_or_create_registries(client, targets, current, LOGGER))


class TestToRegistryUpdate:
    def test_credential_becomes_the_flat_fields_of_the_update_request(self):
        update = to_registry_update(TARGET)

        assert update["access_key"] == "user"
        assert update["access_secret"] == "new-secret"
        assert update["credential_type"] == "basic"
        assert "credential" not in update

    def test_other_fields_are_kept(self):
        update = to_registry_update(TARGET)

        assert update["name"] == "docker.io"
        assert update["url"] == "https://index.docker.io/v1/"
        assert update["description"] == "Docker Hub registry."

    def test_a_registry_without_credential_has_no_credential_fields(self):
        update = to_registry_update(
            {
                "name": "registry.io",
                "url": "https://registry.io",
                "type": "docker-registry",
            }
        )

        assert (
            not {"access_key", "access_secret", "credential_type", "credential"}
            & update.keys()
        )

    def test_the_configuration_is_not_changed(self):
        target = {**TARGET, "credential": dict(TARGET["credential"])}

        to_registry_update(target)

        assert target == TARGET


class TestSyncRegistries:
    def test_updating_an_existing_registry_sends_the_changed_password(self):
        client = FakeClient()
        current = {"docker.io": SimpleNamespace(id=3, type="docker-registry")}

        sync(client, [TARGET], current)

        [(_, registry_id, body)] = [
            c for c in client.calls if c[0] == "update_registry"
        ]
        assert registry_id == 3
        assert body["access_secret"] == "new-secret"
        assert "credential" not in body

    def test_creating_a_registry_keeps_the_nested_credential(self):
        client = FakeClient()

        sync(client, [TARGET], {})

        assert client.calls == [("create_registry", TARGET)]

    def test_a_changed_type_recreates_the_registry_with_the_nested_credential(self):
        client = FakeClient()
        current = {"docker.io": SimpleNamespace(id=3, type="harbor")}

        sync(client, [TARGET], current)

        assert ("create_registry", TARGET) in client.calls
        assert ("delete_registry", 3) in client.calls
