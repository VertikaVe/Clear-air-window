"""Storage backends. SQLite by default; DynamoDB for the AWS deployment."""


def create_storage(settings):
    if settings.storage_backend == "dynamodb":
        # Imported lazily so boto3 is only needed when DynamoDB is chosen.
        from .dynamodb import DynamoStorage

        return DynamoStorage(settings)
    from .sqlite import SQLiteStorage

    return SQLiteStorage(settings.database_path, settings.snapshot_retention_days)
