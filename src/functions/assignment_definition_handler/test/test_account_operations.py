import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
sys.modules.setdefault(
    "processing",
    types.SimpleNamespace(
        process_mapdata=None,
        PrincipalNotFound=Exception,
        PermissionSetNotFound=Exception,
        UnsupportedPrincipalType=Exception,
    ),
)
sys.modules.setdefault("config", types.SimpleNamespace(Config_object=object))

import account_operations  # noqa: E402

RECORDS = {
    "maintenance": ["g:mgmt-audit|audit", "g:mgmt-viewer|global-viewer", "g:mgmt-power|power-user"],
    "domain-development": ["g:mgmt-audit|audit", "g:mgmt-viewer|global-viewer", "g:dev|developer"],
}


def controller():
    c = mock.MagicMock()
    c.config.map_sortkey_name = "mappingValue"
    c.config.associationid_concat_char = "|"
    c.data.ACTION_TYPE_CREATE = "CREATE"
    c.data.ACTION_TYPE_DELETE = "DELETE"
    ous = {"ou-old": "maintenance", "ou-new": "domain-development"}
    c.clients.org.describe_ou_name.side_effect = ous.get
    c.clients.dynamodb.query.side_effect = lambda **kw: {
        "Items": [
            {"mappingValue": {"S": f"o:x|{r}"}}
            for r in RECORDS[kw["ExpressionAttributeValues"][":queryValue"]["S"]]
        ]
    }
    return c


class TestMoved(unittest.TestCase):
    def run_move(self, old, new):
        with mock.patch.object(account_operations, "process_records") as pr:
            account_operations.account_operations_handler(
                controller(),
                {
                    "Action": "moved",
                    "AccountId": "1",
                    "AccountOldOuName": old,
                    "AccountOuName": new,
                },
            )
        return {(c.args[2], c.args[3], c.args[4]) for c in pr.call_args_list}

    def test_shared_grants_are_not_deleted(self):
        calls = self.run_move("ou-old", "ou-new")
        self.assertEqual(
            {(p, ps) for p, ps, a in calls if a == "DELETE"}, {("g:mgmt-power", "power-user")}
        )
        self.assertEqual(
            {(p, ps) for p, ps, a in calls if a == "CREATE"},
            {("g:mgmt-audit", "audit"), ("g:mgmt-viewer", "global-viewer"), ("g:dev", "developer")},
        )

    def test_root_is_skipped(self):
        calls = self.run_move("r-root", "ou-old")
        self.assertFalse([c for c in calls if c[2] == "DELETE"])
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
