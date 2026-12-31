"""Alert setup is repeatable, leaves other rules alone and never prints the address."""

import contextlib
import io
import json
import unittest
from types import SimpleNamespace

from operations import alerts

ADDRESS = "on-call@example.com"


class Cloud:
    """Just enough of the Monitoring API to create, list and replace rows."""

    def __init__(self):
        self.data = dict(
            notificationChannels={},
            uptimeCheckConfigs={},
            alertPolicies={"theirs": dict(name="x/theirs", displayName="Someone else")},
        )
        self.fail = False

    def request(self, method, url, params=None, json=None, timeout=None):
        kind, _, uid = url.removeprefix(alerts.API).partition("/")
        rows = self.data[kind]
        if self.fail:
            return SimpleNamespace(ok=False, status_code=403, text=ADDRESS)
        if method == "GET":
            body = {kind: list(rows.values())}
        else:
            uid = uid or f"{kind}-{len(rows)}"
            body = rows[uid] = dict(json, name=f"projects/x/{kind}/{uid}")
        return SimpleNamespace(ok=True, status_code=200, json=lambda: body)


class Alerts(unittest.TestCase):
    def run_quietly(self, fn, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fn(*args)
        self.assertNotIn(ADDRESS, out.getvalue())
        return out.getvalue()

    def test_apply_twice_keeps_one_of_each(self):
        cloud = Cloud()
        console = alerts.Console(cloud)
        self.run_quietly(alerts.apply, console, ADDRESS)
        first = json.dumps(cloud.data, sort_keys=True)
        self.run_quietly(alerts.apply, console, ADDRESS)
        self.assertEqual(json.dumps(cloud.data, sort_keys=True), first)
        self.assertEqual(
            {k: len(v) for k, v in cloud.data.items()},
            dict(notificationChannels=1, uptimeCheckConfigs=1, alertPolicies=5),
        )
        self.assertEqual(
            cloud.data["alertPolicies"]["theirs"],
            dict(name="x/theirs", displayName="Someone else"),
        )
        channel = cloud.data["notificationChannels"]["notificationChannels-0"]["name"]
        ours = [p for k, p in cloud.data["alertPolicies"].items() if k != "theirs"]
        for policy in ours:
            self.assertEqual(policy["notificationChannels"], [channel])
            self.assertEqual(len(policy["conditions"]), 1)
        down = ours[0]["conditions"][0]["conditionThreshold"]["filter"]
        self.assertIn('check_id="uptimeCheckConfigs-0"', down)
        self.assertIn("alertPolicies 4", self.run_quietly(alerts.status, console))

    def test_refusals_do_not_show_the_address(self):
        cloud = Cloud()
        with self.assertRaises(SystemExit) as wrong:
            alerts.apply(alerts.Console(cloud), "not an address")
        self.assertIn("one email", str(wrong.exception))
        self.assertFalse(cloud.data["notificationChannels"])
        cloud.fail = True
        with self.assertRaises(SystemExit) as refused:
            alerts.apply(alerts.Console(cloud), ADDRESS)
        self.assertNotIn(ADDRESS, str(refused.exception))


if __name__ == "__main__":
    unittest.main()
