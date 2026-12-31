"""The keep-awake switch touches only its own job and stays within the free allowance."""

import contextlib
import io
import unittest
from types import SimpleNamespace

from deploy import awake

REMINDERS = awake.PARENT + "/jobs/asyncclinic-reminders"


class Scheduler:
    def __init__(self, *names):
        self.rows = {n: dict(name=n, state="ENABLED") for n in names}
        self.changes = 0

    def get(self, url, params, timeout):
        assert url == awake.JOBS and "httpTarget" not in params["fields"]
        return self.reply(dict(jobs=list(self.rows.values())) if self.rows else {})

    def post(self, url, json, timeout):
        self.changes += 1
        self.rows[json["name"]] = dict(json, state="ENABLED")
        return self.reply({})

    def delete(self, url, timeout):
        self.changes += 1
        del self.rows[url.split("/v1/")[1]]
        return self.reply({})

    def reply(self, body):
        return SimpleNamespace(ok=True, status_code=200, json=lambda: body)


class Awake(unittest.TestCase):
    def report(self, cloud):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            awake.report(cloud)
        return out.getvalue()

    def test_on_and_off_leave_other_jobs_alone(self):
        cloud = Scheduler(REMINDERS)
        self.assertIn("Keep-awake: OFF", self.report(cloud))
        for on, names in ((True, {REMINDERS, awake.NAME}), (False, {REMINDERS})):
            before = cloud.changes
            awake.switch(cloud, on)
            awake.switch(cloud, on)
            self.assertEqual(set(cloud.rows), names)
            self.assertEqual(cloud.changes, before + 1)
        awake.switch(cloud, True)
        row = cloud.rows[awake.NAME]
        row["status"] = dict(code=-1)
        self.assertIn("first visit within five minutes", self.report(cloud))
        row["lastAttemptTime"] = "2026-12-31T09:35:00Z"
        self.assertIn("last visit failed", self.report(cloud))
        row["status"] = {}
        self.assertRegex(self.report(cloud), "Keep-awake: ENABLED\n")

    def test_a_fourth_job_is_refused(self):
        cloud = Scheduler("a", "b", "c")
        with self.assertRaises(SystemExit):
            awake.switch(cloud, True)
        self.assertEqual(cloud.changes, 0)

    def test_the_visit_reads_no_clinic_data(self):
        target = awake.JOB["httpTarget"]
        self.assertTrue(target["uri"].endswith("run.app/api/access"))
        self.assertEqual(set(target), {"uri", "httpMethod"})


if __name__ == "__main__":
    unittest.main()
