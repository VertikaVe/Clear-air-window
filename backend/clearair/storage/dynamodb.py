"""DynamoDB storage (single table).

pk = "PLACE",            sk = <place id>                 saved places
pk = "SNAP#<place id>",  sk = <observed_at>#<source>     readings, expired by TTL
"""

import logging
from datetime import timedelta
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from ..errors import StorageError
from ..utils.timeutil import parse_iso

log = logging.getLogger(__name__)


class DynamoStorage:
    name = "dynamodb"

    def __init__(self, settings, resource=None):
        self.retention_days = settings.snapshot_retention_days
        options = {
            "region_name": settings.aws_region,
            "config": Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 3, "mode": "standard"}),
        }
        local = settings.dynamodb_endpoint_url
        if local:
            options["endpoint_url"] = local
            # Local emulators accept any credentials; never send real ones to them.
            options.update(aws_access_key_id="local", aws_secret_access_key="local", aws_session_token=None)
        try:
            self._resource = resource or boto3.resource("dynamodb", **options)
            self.table = self._resource.Table(settings.dynamodb_table)
            if local:
                self._ensure_table(settings.dynamodb_table)
        except (BotoCoreError, ClientError, ValueError) as exc:
            raise StorageError("DynamoDB is unavailable. Is the local emulator running?") from exc

    def _ensure_table(self, name: str) -> None:
        """Local development only; in AWS the SAM template creates the table."""
        try:
            self._resource.create_table(
                TableName=name,
                KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
                AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"},
                                      {"AttributeName": "sk", "AttributeType": "S"}],
                BillingMode="PAY_PER_REQUEST",
            ).wait_until_exists()
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ResourceInUseException":
                raise

    def _call(self, operation, **kwargs):
        try:
            return operation(**kwargs)
        except (BotoCoreError, ClientError) as exc:
            log.error("DynamoDB request failed: %s", type(exc).__name__)
            raise StorageError("DynamoDB is unavailable.") from exc

    def _query(self, condition) -> list[dict]:
        items, kwargs = [], {"KeyConditionExpression": condition, "ConsistentRead": True}
        while True:
            page = self._call(self.table.query, **kwargs)
            items += page.get("Items", [])
            if "LastEvaluatedKey" not in page:
                return [_plain(item) for item in items]
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def list_places(self) -> list[dict]:
        places = self._query(Key("pk").eq("PLACE"))
        return sorted(places, key=lambda p: (p["created_at"], p["id"]))

    def add_place(self, place: dict) -> None:
        # Same behaviour as SQLite: re-saving a spot only renames it.
        self._call(
            self.table.update_item,
            Key={"pk": "PLACE", "sk": place["id"]},
            UpdateExpression="SET #n = :n, id = :i, latitude = if_not_exists(latitude, :la), "
                             "longitude = if_not_exists(longitude, :lo), created_at = if_not_exists(created_at, :c)",
            ExpressionAttributeNames={"#n": "name"},
            ExpressionAttributeValues={":n": place["name"], ":i": place["id"], ":la": Decimal(str(place["latitude"])),
                                       ":lo": Decimal(str(place["longitude"])), ":c": place["created_at"]},
        )

    def delete_place(self, place_id: str) -> bool:
        pk = f"SNAP#{place_id}"
        exists = "Item" in self._call(self.table.get_item, Key={"pk": "PLACE", "sk": place_id}, ConsistentRead=True)
        if not exists:
            return False
        keys = self._query(Key("pk").eq(pk))  # snapshots first, so a failure leaves a retryable place
        try:
            with self.table.batch_writer() as batch:
                for snapshot in keys:
                    batch.delete_item(Key={"pk": pk, "sk": f"{snapshot['observed_at']}#{snapshot['source']}"})
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("DynamoDB is unavailable.") from exc
        self._call(self.table.delete_item, Key={"pk": "PLACE", "sk": place_id})
        return True

    def save_snapshot(self, snapshot: dict) -> None:
        expires = parse_iso(snapshot["observed_at"]) + timedelta(days=self.retention_days)
        self._call(
            self.table.put_item,
            Item=_item(
                {
                    "pk": f"SNAP#{snapshot['place_id']}",
                    "sk": f"{snapshot['observed_at']}#{snapshot['source']}",
                    "ttl": int(expires.timestamp()),
                    **snapshot,
                }
            ),
        )

    def list_snapshots(self, place_id: str, since: str) -> list[dict]:
        return self._query(Key("pk").eq(f"SNAP#{place_id}") & Key("sk").gte(since))


def _item(data: dict) -> dict:
    return {k: Decimal(str(v)) if isinstance(v, float) else v for k, v in data.items() if v is not None}


def _plain(item: dict) -> dict:
    def convert(value):
        if isinstance(value, Decimal):
            return int(value) if value == value.to_integral_value() else float(value)
        return value

    return {k: convert(v) for k, v in item.items() if k not in ("pk", "sk", "ttl")}
