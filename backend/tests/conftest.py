import os
import shutil
import tempfile

_TEST_DATA_DIR = tempfile.mkdtemp(prefix="finai_test_db_")
os.environ["FINAI_DATA_DIR"] = _TEST_DATA_DIR
os.environ["DATABASE_URL"] = ""


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TEST_DATA_DIR, ignore_errors=True)
