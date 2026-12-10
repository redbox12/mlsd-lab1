from dataclasses import dataclass
from datetime import datetime

# Контракт события: обязательные поля и допустимые типы действий.
REQUIRED_FIELDS = ["event_id", "timestamp", "user_id", "item_id", "event_type"]
ALLOWED_EVENT_TYPES = ["view", "click", "purchase"]

# Группы проверок, в таком порядке они идут в отчёте.
GROUPS = ["schema", "range", "uniqueness", "freshness"]


@dataclass
class Event:
    event_id: str
    timestamp: datetime
    user_id: int
    item_id: int
    event_type: str

    def to_dict(self):
        # Время всегда пишем в UTC с суффиксом Z.
        text = self.timestamp.strftime("%Y-%m-%dT%H:%M:%S")
        if self.timestamp.microsecond != 0:
            text = text + "." + str(self.timestamp.microsecond).zfill(6)
        text = text + "Z"
        result = {}
        result["event_id"] = self.event_id
        result["timestamp"] = text
        result["user_id"] = self.user_id
        result["item_id"] = self.item_id
        result["event_type"] = self.event_type
        return result
