from datetime import timedelta

from ..errors import ConflictError, NotFoundError
from ..utils.timeutil import iso, utc_now
from ..utils.validation import place_id

MAX_PLACES = 20


class PlaceService:
    def __init__(self, storage, clock=utc_now):
        self.storage, self.clock = storage, clock

    def list_all(self) -> list[dict]:
        return self.storage.list_places()

    def get(self, pid: str) -> dict:
        for place in self.storage.list_places():
            if place["id"] == pid:
                return place
        raise NotFoundError("That saved place does not exist.")

    def add(self, name: str, lat: float, lon: float) -> dict:
        pid = place_id(lat, lon)
        existing = self.storage.list_places()
        match = next((p for p in existing if p["id"] == pid), None)
        if not match and len(existing) >= MAX_PLACES:
            raise ConflictError(f"You can save up to {MAX_PLACES} places. Remove one first.")
        place = {
            "id": pid, "name": name, "latitude": round(lat, 4), "longitude": round(lon, 4),
            "created_at": match["created_at"] if match else iso(self.clock()),
        }
        self.storage.add_place(place)
        return place

    def delete(self, pid: str) -> None:
        if not self.storage.delete_place(pid):
            raise NotFoundError("That saved place does not exist.")

    def snapshots(self, pid: str, days: int) -> list[dict]:
        self.get(pid)
        return self.storage.list_snapshots(pid, iso(self.clock() - timedelta(days=days)))
