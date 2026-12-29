# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from collections import defaultdict
from urllib.parse import urljoin

import requests
from requests.auth import HTTPBasicAuth


class JiraClient:
    @staticmethod
    def convert_seconds_to_jira_time(seconds):
        weeks, remainder = divmod(seconds, 5 * 8 * 3600)
        days, remainder = divmod(remainder, 8 * 3600)
        hours, remainder = divmod(remainder, 3600)
        minutes, _ = divmod(remainder, 60)

        jira_time = []
        if weeks > 0:
            jira_time.append(f"{weeks}w")
        if days > 0:
            jira_time.append(f"{days}d")
        if hours > 0:
            jira_time.append(f"{hours}h")
        if minutes > 0:
            jira_time.append(f"{minutes}m")

        return " ".join(jira_time) if jira_time else "0s"

    def __init__(self, settings):
        # Ensure the url ends with a slash otherwise the urljoin will mess up
        # (in case you forget to read the docs and you don't put the slash in the config ;P)
        self.jira_url = settings.jira_url.rstrip("/") + "/"
        self.jira_api_token = settings.jira_api_token
        self.jira_account_email = settings.jira_account_email
        self.jira_session, self.account_id = self.init_jira_session()
        # issue reference (key or id) -> (id, key), or the reason of the failure
        self._issue_cache = {}

    def init_jira_session(self):
        session = requests.Session()
        session.headers.update(
            {
                "Accept": "application/json",
            }
        )
        session.auth = HTTPBasicAuth(self.jira_account_email, self.jira_api_token)
        resp = session.get(urljoin(self.jira_url, "rest/api/3/myself"))
        if resp.status_code == 200:
            return session, resp.json()["accountId"]
        elif resp.status_code == 401:
            raise Exception("Error: Jira authentication failed.")
        elif resp.status_code == 403:
            raise Exception(
                "Jira credentials seems to be correct, but this user does "
                "not have permission to log in.\nTry to log in via browser, "
                f"maybe you need to answer a security question: {self.jira_url}"
            )
        else:
            raise Exception(
                f"Something went wrong, Jira gave {resp.status_code} status code."
            )

    def get_issue(self, issue, fields="*all"):
        url = urljoin(self.jira_url, f"rest/api/latest/issue/{issue}")
        return self.jira_session.get(url, params={"fields": fields})

    def resolve_issue(self, ref):
        """Return `((id, key), None)` for an issue given by key or id, else `(None, reason)`.

        Results (also the failures) are kept for the lifetime of the client: a
        week of worklogs only costs one Jira request per distinct issue.
        """
        cache_key = str(ref)
        if cache_key not in self._issue_cache:
            res = self.get_issue(ref, "id,key")
            if res.status_code == 200:
                data = res.json()
                found = (data["id"], data["key"])
                for alias in (cache_key, str(found[0]), found[1]):
                    self._issue_cache[alias] = found
            else:
                self._issue_cache[cache_key] = res.reason
        cached = self._issue_cache[cache_key]
        if isinstance(cached, tuple):
            return cached, None
        return None, cached

    def populate_issue_field(self, logs):
        new_logs = []
        errors = defaultdict(list)
        for log in logs:
            found, reason = self.resolve_issue(log.jira_ref)
            if found:
                # Ensure both keys are properly set
                # as this log entry can come from gtimelog (no id)
                # or from tempo api (no key)
                log.id, log.issue = found
                new_logs.append(log)
            else:
                errors[reason].append(log)

        return new_logs, errors

    def repair_estimate(self, issue):
        response = self.get_issue(issue)
        if not response.ok:
            raise Exception(f"Cannot fetch information for issue: {issue}")
        try:
            timetracking = response.json()["fields"]["timetracking"]
            original_estimate_s = timetracking["originalEstimateSeconds"]
            original_estimate = timetracking["originalEstimate"]
            timespent_s = timetracking["timeSpentSeconds"]
            diff_o_e_vs_t_s = original_estimate_s - timespent_s
            remaining_estimate_s = diff_o_e_vs_t_s if diff_o_e_vs_t_s >= 0 else 0

            payload = {
                "fields": {
                    "timetracking": {
                        "originalEstimate": original_estimate,
                        "originalEstimateSeconds": original_estimate_s,
                        "remainingEstimateSeconds": remaining_estimate_s,
                        "remainingEstimate": self.convert_seconds_to_jira_time(
                            remaining_estimate_s
                        ),
                    }
                }
            }
            url = urljoin(self.jira_url, f"/rest/api/latest/issue/{issue}")
            self.jira_session.put(url, json=payload)
        except KeyError as err:
            raise Exception(
                f"repair_estimate: impossible to edit remaining estimate for {issue}. Check permissions and jira workflow. Maybe the `originalEstimate` field is not editable."
            ) from err

    def get_display_name(self, user_url):
        """Return the display name of the user behind a Jira `self` URL."""
        return self.jira_session.get(user_url).json()["displayName"]
