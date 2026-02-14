import unittest

from backend.utils.github_repo import normalize_github_repo, safe_workdir_slug


class TestGitHubRepoUtils(unittest.TestCase):
    def test_normalize_github_repo_owner_repo_passthrough(self):
        self.assertEqual(
            normalize_github_repo("ixgnoy/test-signup-app"),
            "ixgnoy/test-signup-app",
        )

    def test_normalize_github_repo_https_url(self):
        self.assertEqual(
            normalize_github_repo("https://github.com/ixgnoy/test-signup-app"),
            "ixgnoy/test-signup-app",
        )

    def test_normalize_github_repo_https_url_with_git_suffix(self):
        self.assertEqual(
            normalize_github_repo("https://github.com/ixgnoy/test-signup-app.git"),
            "ixgnoy/test-signup-app",
        )

    def test_normalize_github_repo_ssh_url(self):
        self.assertEqual(
            normalize_github_repo("git@github.com:ixgnoy/test-signup-app.git"),
            "ixgnoy/test-signup-app",
        )

    def test_safe_workdir_slug_strips_windows_invalid_chars(self):
        slug = safe_workdir_slug("https://github.com/ixgnoy/test-signup-app")
        self.assertNotIn(":", slug)
        self.assertNotIn("/", slug)
        self.assertNotIn("\\", slug)


if __name__ == "__main__":
    unittest.main()
