"""Offline tests for conflict-safe, never-fabricated quote reconciliation."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from tools.merge_capture_staging import reconcile


IDS = ["kua1","kua2","kua3a","kua3b","kua4","kua5","kua6","kua7","kua8"]


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def quote(region, time, value=92, quality="usable"):
    return {"region":region, "observed_at":time, "best_ratio":value,
            "quality":quality,"offers_count":32,"contributing_retail_platforms":2}


def attempt(at, outcome="success"):
    return {"attempted_at":at,"outcome":outcome,
            **({"quality":"usable"} if outcome=="success" else {"reason":"ValueError"})}


class CaptureReconcileTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.base=root/"base"
        self.captured=root/"captured"
        self.dest=root/"dest"
        self.base.mkdir()
        manifest={"default_region":"kua2","regions":[{"id":r,"name":r} for r in IDS]}
        write(self.base/"regions.json",manifest)
        status={"schema_version":1,"regions":{},"history":{}}
        for region in IDS:
            write(self.base/f"{region}.json",
                  {"schema_version":1,"region":region,"samples":[quote(region,"2026-12-20T01:05:00+00:00",90)]})
            record=attempt("2026-12-20T01:05:40+00:00")
            status["regions"][region]=record
            status["history"][region]=[record]
        write(self.base/"collection_status.json",status)
        shutil.copytree(self.base,self.captured)
        shutil.copytree(self.base,self.dest)

    def add_quote(self, root, region, when, value, quality="usable"):
        path=root/f"{region}.json"
        history=read(path)
        history["samples"].append(quote(region,when,value,quality))
        write(path,history)

    def set_attempt(self, root, region, at, outcome="success"):
        path=root/"collection_status.json"
        doc=read(path)
        new=attempt(at,outcome)
        doc["regions"][region]=new
        doc["history"][region].append(new)
        write(path,doc)

    def test_union_with_concurrent_remote_and_same_hour_duplicate(self):
        for region in IDS:
            self.add_quote(self.captured,region,"2026-12-20T02:25:00+00:00",95)
            self.set_attempt(self.captured,region,"2026-12-20T02:25:40+00:00")
        self.add_quote(self.dest,"kua2","2026-12-20T02:10:00+00:00",91)
        self.set_attempt(self.dest,"kua2","2026-12-20T02:10:30+00:00")
        self.add_quote(self.dest,"kua3a","2026-12-20T03:05:00+00:00",96)
        self.set_attempt(self.dest,"kua3a","2026-12-20T03:05:45+00:00")

        info=reconcile(self.base,self.captured,self.dest)
        self.assertEqual(info["added"],8)
        self.assertEqual(info["duplicate_hour_skipped"],1)
        for region in IDS:
            d=read(self.dest/f"{region}.json")
            self.assertEqual(d["samples"][0]["best_ratio"],90)
            self.assertEqual(len(d["samples"]),3 if region=="kua3a" else 2)
        # Remote wins for the same hour; real historical observations are kept.
        self.assertEqual(read(self.dest/"kua2.json")["samples"][-1]["best_ratio"],91)
        self.assertEqual([r["best_ratio"] for r in read(self.dest/"kua3a.json")["samples"]],[90,95,96])
        status=read(self.dest/"collection_status.json")
        self.assertEqual(status["regions"]["kua3a"]["attempted_at"],"2026-12-20T03:05:45+00:00")
        self.assertEqual(status["regions"]["kua2"]["attempted_at"],"2026-12-20T02:25:40+00:00")
        self.assertEqual(len(status["history"]["kua2"]),3)

    def test_staged_failure_is_not_fabricated_as_quote(self):
        self.set_attempt(self.captured,"kua2","2026-12-20T02:25:40+00:00","failed")
        result=reconcile(self.base,self.captured,self.dest)
        self.assertEqual(result["added"],0)
        self.assertEqual(result["files_changed"],1)
        self.assertEqual(len(read(self.dest/"kua2.json")["samples"]),1)
        self.assertEqual(read(self.dest/"collection_status.json")["regions"]["kua2"]["outcome"],"failed")

    def test_duplicate_hour_is_timezone_aware(self):
        self.add_quote(self.dest,"kua2","2026-12-20T02:10:00+00:00",91)
        self.add_quote(self.captured,"kua2","2026-12-20T10:15:00+08:00",92)
        info=reconcile(self.base,self.captured,self.dest)
        self.assertEqual(info["added"],0)
        self.assertEqual(info["duplicate_hour_skipped"],1)
        self.assertEqual(len(read(self.dest/"kua2.json")["samples"]),2)

    def test_original_histories_must_never_be_mutated(self):
        self.add_quote(self.captured,"kua2","2026-12-20T02:15:00+00:00",92)
        path=self.captured/"kua2.json"
        doc=read(path)
        doc["samples"][0]["best_ratio"]=1
        write(path,doc)
        before=(self.dest/"kua2.json").read_bytes()
        with self.assertRaisesRegex(ValueError,"modified its original"):
            reconcile(self.base,self.captured,self.dest)
        self.assertEqual((self.dest/"kua2.json").read_bytes(),before)

    def test_remote_history_changes_fail_closed_without_partial_write(self):
        self.add_quote(self.captured,"kua1","2026-12-20T02:15:00+00:00",92)
        remote=self.dest/"kua2.json"
        doc=read(remote)
        doc["samples"][0]["best_ratio"]=1
        write(remote,doc)
        before=(self.dest/"kua1.json").read_bytes()
        with self.assertRaisesRegex(ValueError,"Remote kua2 history changed"):
            reconcile(self.base,self.captured,self.dest)
        self.assertEqual((self.dest/"kua1.json").read_bytes(),before)

    def test_no_change_does_not_rewrite_even_status(self):
        paths=[self.dest/"kua2.json",self.dest/"collection_status.json"]
        before=[p.read_bytes() for p in paths]
        self.assertEqual(reconcile(self.base,self.captured,self.dest),
                         {"added":0,"duplicate_hour_skipped":0,"files_changed":0})
        self.assertEqual([p.read_bytes() for p in paths],before)

    def test_keeps_only_40_recent_attempts(self):
        path=self.dest/"collection_status.json"
        s=read(path)
        history=[attempt(f"2026-12-{day:02d}T01:05:00+00:00")
                 for day in range(1,21)]
        history+= [attempt(f"2026-12-{day:02d}T02:05:00+00:00")
                   for day in range(1,21)]
        s["history"]["kua2"]=history
        s["regions"]["kua2"]=history[-1]
        write(path,s)
        self.set_attempt(self.captured,"kua2","2026-12-20T02:25:40+00:00")
        reconcile(self.base,self.captured,self.dest)
        self.assertEqual(len(read(path)["history"]["kua2"]),40)
        self.assertEqual(read(path)["history"]["kua2"][-1]["attempted_at"],
                         "2026-12-20T02:25:40+00:00")


if __name__=="__main__":
    unittest.main()
