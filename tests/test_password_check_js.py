"""The script that checks the password in the browser must agree with the server."""
import json
import shutil
import subprocess

import pytest

from lib.password_policy import check_password, page_policy

CASES = [
    ("", "marco"), ("short", "marco"), ("a" * 15, "marco"), ("abcdefghijklmno", "marco"),
    ("zyxwvutsrqponml", "marco"), ("123456789012345", "marco"), ("543210987654321", "marco"),
    ("1357913579135791", "marco"), ("passwordpassword", "marco"), ("Password1234567!", "marco"),
    ("correct horse battery staple", "marco"), ("my-marco-is-secret-1", "marco"), ("MARCO-is-in-here-now", "marco"),
    ("abc-abc-abc-abc", "admin"), ("aabbaabbaabbaabb", "marco"), ("p@ssw0rdp@ssw0rd", "marco"),
    ("x" * 129, "marco"), ("y" * 128, "marco"), ("una frase molto lunga e chiara", "marco"),
    ("àèìòùàèìòùàèìòùà", "marco"), ("spiderweb123", "marco"), ("S p i d e r w e b", "marco"),
    ("this is fine and long", "mar"), ("with-mar-inside-it-long", "mar"), ("with-ab12-inside-it-long", "AB12"),
]

SCRIPT = """
const { checkPassword } = require('./static/js/dev/password_check.js');
const policy = JSON.parse(process.argv[1]);
policy.common = new Set(policy.common);
const cases = JSON.parse(require('fs').readFileSync(0, 'utf8'));
console.log(JSON.stringify(cases.map(([pw, user]) => checkPassword(pw, user, policy).every((r) => r.state === 'ok'))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_browser_check_agrees_with_the_server():
    out = subprocess.run(["node", "-e", SCRIPT, json.dumps(page_policy())], input=json.dumps(CASES),
                         capture_output=True, text=True, check=True).stdout
    browser = json.loads(out)
    server = [check_password(pw, user) is None for pw, user in CASES]
    assert browser == server, [c for c, b, s in zip(CASES, browser, server) if b != s]


def test_policy_for_the_pages():
    policy = page_policy()
    assert policy["min"] == 15 and policy["max"] == 128
    assert "password" in policy["common"] and policy["common"] == sorted(policy["common"])
