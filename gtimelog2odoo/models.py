# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).


class Worklog:
    def __init__(self, _id, issue, duration, date, comment, tempo_id=None):
        self.id = int(_id) if _id else None
        self.issue = issue
        self.duration = duration
        self.date = date
        self.comment = comment
        # id of the worklog in Tempo, needed to delete it (None for gtimelog)
        self.tempo_id = tempo_id

    __slots__ = ("id", "issue", "duration", "date", "comment", "tempo_id")

    def _asdict(self):
        return {k: getattr(self, k) for k in ("issue", "duration", "date", "comment")}

    def __eq__(self, other):
        d1 = self._asdict()
        d2 = other._asdict()
        return d1 == d2

    @property
    def human_duration(self):
        return self._human_duration(self.duration)

    @classmethod
    def _human_duration(cls, duration):
        hours = minutes = 0
        if duration:
            hours = int(duration // 3600)
            minutes = int(duration % 3600 / 60)
        return f"{hours}h {minutes:02}m"

    @property
    def jira_ref(self):
        # When loaded from gtimelog we don't have the ID
        if self.id:
            return self.id
        return self.issue
