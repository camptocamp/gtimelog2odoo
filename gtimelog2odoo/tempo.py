# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from urllib.parse import urljoin

import requests
from dateutil import parser

from .models import Worklog


class TempoClient:
    """Tempo Cloud API: worklogs and timesheet approvals."""

    def __init__(self, config: dict, account_id):
        self.tempo_url = config.get("tempo_url", "").rstrip("/") + "/"
        self.tempo_api_token = config.get("tempo_api_token")
        self.account_id = account_id
        self.tempo_session = self.init_tempo_session()
        self.worklog_url = urljoin(self.tempo_url, f"worklogs/user/{self.account_id}")
        self.worklog_create_url = urljoin(self.tempo_url, "worklogs")
        self.timesheet_get_reviewers_url = urljoin(
            self.tempo_url, f"timesheet-approvals/user/{self.account_id}/reviewers"
        )
        self.timesheet_state_url = urljoin(
            self.tempo_url, f"timesheet-approvals/user/{self.account_id}"
        )
        self.timesheet_submit_url = urljoin(
            self.tempo_url, f"timesheet-approvals/user/{self.account_id}/submit"
        )

    def init_tempo_session(self):
        session = requests.Session()
        session.headers.update(
            {
                "Accept": "application/json",
                "Authorization": f"Bearer {self.tempo_api_token}",
            }
        )
        return session

    def _prepare_params_from_date_window(self, date_window):
        return {
            "from": date_window.start.date().isoformat(),
            "to": date_window.stop.date().isoformat(),
        }

    def get_worklogs(self, date_window):
        url = self.worklog_url
        params = self._prepare_params_from_date_window(date_window)
        params.update(
            {
                "offset": 0,
                "limit": 9999,
            }
        )
        response = self.tempo_session.get(url, params=params)
        if response.status_code == 200:
            entries = response.json()["results"]
            worklogs = []
            for entry in entries:
                worklogs.append(
                    Worklog(
                        entry["issue"]["id"],
                        None,  # Populated later
                        entry["timeSpentSeconds"],
                        parser.parse(entry["startDate"]).date(),
                        entry["description"],
                    )
                )

            return worklogs
        else:
            raise Exception(
                f"Error when requesting Jira: {response.status_code} {response.text}"
            )

    def create_worklog(self, worklog):
        values = {
            "issueId": worklog.id,
            "authorAccountId": self.account_id,
            "description": worklog.comment,
            "startDate": worklog.date.strftime("%Y-%m-%d"),
            "startTime": "02:00:00",
            "timeSpentSeconds": worklog.duration,
        }

        response = self.tempo_session.post(
            self.worklog_create_url,
            json=values,
        )
        if response.ok:
            return response
        else:
            raise Exception(
                f"Error when creating workkog: {response.status_code} {response.text}"
            )

    def delete_worklog(self, worklog):
        url = urljoin(self.worklog_url, worklog.id)
        return self.tempo_session.delete(url)

    def get_reviewers(self):
        """Return the raw reviewers (`accountId`, `self` URL, ...)."""
        response = self.tempo_session.get(self.timesheet_get_reviewers_url)
        return response.json()["results"]

    def get_timesheet_state(self, date_window):
        response = self.tempo_session.get(
            self.timesheet_state_url,
            params=self._prepare_params_from_date_window(date_window),
        )
        response.raise_for_status()
        return response.json()["status"]["key"]

    def submit_timesheet(self, date_window, reviewer_id, comment=None):
        content = {
            "reviewerAccountId": reviewer_id,
        }
        if comment is not None:
            content["comment"] = comment
        response = self.tempo_session.post(
            self.timesheet_submit_url,
            params=self._prepare_params_from_date_window(date_window),
            json=content,
        )
        response.raise_for_status()
        return True
