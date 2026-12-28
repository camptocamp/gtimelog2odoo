# Copyright 2019 Camptocamp SA
# License MIT (https://opensource.org/licenses/MIT).

from datetime import datetime, timedelta
from urllib.parse import urlparse

try:
    import odoorpc
    from tzlocal import get_localzone
except ImportError:
    odoorpc = get_localzone = None


class OdooClient:
    def __init__(self, settings):
        if odoorpc is None:
            raise ImportError(
                "Odoo attendances need odoorpc and tzlocal: install gtimelog2odoo[attendance]"
            )
        self.client = odoorpc.ODOO(
            host=urlparse(settings.odoo_url).netloc,
            protocol=settings.odoo_protocol,
            port=settings.odoo_port,
        )
        self.client.login(
            db=settings.odoo_db,
            login=settings.odoo_user,
            password=settings.odoo_password,
        )
        self._attendance_default = None
        self._uid = self._get_uid()

    @staticmethod
    def _get_tz_offset():
        tz = get_localzone()
        return datetime.now(tz=tz).utcoffset().total_seconds()

    def _get_uid(self):
        return self.client.env.uid

    def _attendance_defaults(self):
        if self._attendance_default is None:
            self._attendance_default = self.client.env["hr.attendance"].default_get(
                ["employee_id"]
            )
        return self._attendance_default

    def drop_attendances(self, date_window):
        """Delete the attendances of the window, return the ids that could not be."""
        employee_id = self._attendance_defaults()["employee_id"]
        attendance_ids = self.client.env["hr.attendance"].search(
            [
                ("employee_id", "=", employee_id),
                ("check_in", ">=", date_window.start.isoformat()),
                "|",
                ("check_out", "<=", date_window.stop.isoformat()),
                ("check_out", "=", None),
            ]
        )
        # TODO: we should avoid deletion of all records when not required.
        # If they have not changed, it's pointless to do it.
        not_removed = []
        if attendance_ids:
            try:
                self.client.env["hr.attendance"].unlink(attendance_ids)
            except odoorpc.error.RPCError:
                for attendance_id in attendance_ids:
                    try:
                        self.client.env["hr.attendance"].unlink(attendance_id)
                    except odoorpc.error.RPCError:
                        not_removed.append(attendance_id)
        return not_removed

    def create_attendance(self, check_in, check_out):
        """Create an attendance, return False if Odoo refused it."""
        delta = timedelta(seconds=self._get_tz_offset())
        values = {
            "employee_id": self._attendance_defaults()["employee_id"],
            "check_in": (check_in - delta).strftime("%Y-%m-%d %H:%M:%S"),
            "check_out": (
                check_out and (check_out - delta).strftime("%Y-%m-%d %H:%M:%S")
            ),
        }
        try:
            self.client.env["hr.attendance"].create(values)
        except odoorpc.error.RPCError:
            return False
        return True
