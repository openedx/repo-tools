# pylint: disable=missing-module-docstring,missing-class-docstring

import base64
import os
from unittest import TestCase
from unittest.mock import MagicMock, Mock, mock_open, patch

from github import GithubException, GithubObject, UnknownObjectException

from edx_repo_tools.pull_request_creator import GitHubHelper, PullRequestCreator


class HelpersTestCase(TestCase):
    def test_close_existing_pull_requests(self):
        """
        Make sure we close only PR's by the correct author.
        """

        incorrect_pr_one = Mock()
        incorrect_pr_one.user.name = "Not John"
        incorrect_pr_one.user.login = "notJohn"
        incorrect_pr_one.number = 1
        incorrect_pr_one.head.ref = "incorrect-branch-name"
        incorrect_pr_one.base.ref = "master"

        incorrect_pr_two = Mock()
        incorrect_pr_two.user.name = "John Smith"
        incorrect_pr_two.user.login = "johnsmithiscool100"
        incorrect_pr_two.number = 2
        incorrect_pr_two.head.ref = "incorrect-branch-name-2"
        incorrect_pr_two.base.ref = "master"

        incorrect_pr_three = Mock()
        incorrect_pr_three.user.name = "John Smith"
        incorrect_pr_three.user.login = "fakeuser100"
        incorrect_pr_three.number = 5
        incorrect_pr_three.head.ref = "jenkins/upgrade-python-requirements-ce0515e"
        incorrect_pr_three.base.ref = "some-other-branch"

        correct_pr_one = Mock()
        correct_pr_one.user.name = "John Smith"
        correct_pr_one.user.login = "fakeuser100"
        correct_pr_one.number = 3
        correct_pr_one.head.ref = "repo-tools/upgrade-python-requirements-ce0515e"
        correct_pr_one.base.ref = "master"

        correct_pr_two = Mock()
        correct_pr_two.user.name = "John Smith"
        correct_pr_two.user.login = "fakeuser100"
        correct_pr_two.number = 4
        correct_pr_two.head.ref = "repo-tools/upgrade-python-requirements-0c51f37"
        correct_pr_two.base.ref = "master"

        mock_repo = Mock()
        mock_repo.get_pulls = MagicMock(
            return_value=[
                incorrect_pr_one,
                incorrect_pr_two,
                incorrect_pr_three,
                correct_pr_one,
                correct_pr_two,
            ]
        )

        deleted_pulls = GitHubHelper().close_existing_pull_requests(
            mock_repo, "fakeuser100", "John Smith"
        )
        assert deleted_pulls == [3, 4]
        assert not incorrect_pr_one.edit.called
        assert not incorrect_pr_two.edit.called
        assert not incorrect_pr_three.edit.called
        assert correct_pr_one.edit.called
        assert correct_pr_two.edit.called

    def test_verify_reviewers_tagged_ignores_username_case(self):
        """
        GitHub usernames are case-insensitive, so the case of a requested
        reviewer doesn't have to match the login that GitHub reports.
        """
        pull_request = Mock()
        pull_request.get_review_requests.return_value = ([Mock(login="FakeUser")], [])

        GitHubHelper().verify_reviewers_tagged(
            pull_request, ["fakeuser"], GithubObject.NotSet
        )

    def test_verify_reviewers_tagged_missing_user(self):
        """
        A requested reviewer who wasn't tagged is still an error.
        """
        pull_request = Mock()
        pull_request.get_review_requests.return_value = ([Mock(login="FakeUser")], [])

        with self.assertRaisesRegex(Exception, "requested reviewers were not tagged"):
            GitHubHelper().verify_reviewers_tagged(
                pull_request, ["fakeuser", "someone-else"], GithubObject.NotSet
            )

    def test_get_updated_files_list_no_change(self):
        git_instance = Mock()
        git_instance.ls_files = MagicMock(return_value="")
        with patch(
            "edx_repo_tools.pull_request_creator.Git", return_value=git_instance
        ):
            result = GitHubHelper().get_updated_files_list("edx-platform")
            assert result == []

    def test_get_updated_files_list_with_changes(self):
        git_instance = Mock()
        git_instance.ls_files = MagicMock(return_value="file1\nfile2")
        with patch(
            "edx_repo_tools.pull_request_creator.Git", return_value=git_instance
        ):
            result = GitHubHelper().get_updated_files_list("edx-platform")
            assert result == ["file1", "file2"]

    def test_update_list_of_files_no_change(self):
        repo_mock = Mock()
        repo_root = "../../edx-platform"
        file_path_list = []
        commit_message = "commit"
        sha = "abc123"
        username = "fakeusername100"

        return_sha = GitHubHelper().update_list_of_files(
            repo_mock, repo_root, file_path_list, commit_message, sha, username
        )
        assert return_sha is None
        assert not repo_mock.create_git_tree.called
        assert not repo_mock.create_git_commit.called

    @patch(
        "edx_repo_tools.pull_request_creator.GitHubHelper.get_file_contents",
        return_value=None,
    )
    @patch("edx_repo_tools.pull_request_creator.InputGitAuthor", return_value=Mock())
    @patch(
        "edx_repo_tools.pull_request_creator.InputGitTreeElement", return_value=Mock()
    )
    # pylint: disable=unused-argument
    def test_update_list_of_files_with_changes(
        self, get_file_contents_mock, author_mock, git_tree_mock
    ):
        repo_mock = Mock()
        repo_root = "../../edx-platform"
        file_path_list = ["path/to/file1", "path/to/file2"]
        commit_message = "commit"
        sha = "abc123"
        username = "fakeusername100"

        return_sha = GitHubHelper().update_list_of_files(
            repo_mock, repo_root, file_path_list, commit_message, sha, username
        )
        assert repo_mock.create_git_tree.called
        assert repo_mock.create_git_commit.called
        assert return_sha is not None

    # pylint: enable=unused-argument

    def test_get_file_contents(self):
        with patch("builtins.open", mock_open(read_data="data")) as mock_file:
            contents = GitHubHelper().get_file_contents(
                "../../edx-platform", "path/to/file"
            )
            mock_file.assert_called_with(
                "../../edx-platform/path/to/file", "r", encoding="utf-8"
            )
            assert contents == "data"

    def test_delete_branch(self):
        repository = MagicMock()

        GitHubHelper().delete_branch(repository, "repo-tools/test-1234567")

        repository.get_git_ref.assert_called_once_with("heads/repo-tools/test-1234567")
        repository.get_git_ref.return_value.delete.assert_called_once_with()

    def test_delete_branch_already_missing(self):
        """A branch that is already gone counts as deleted."""
        repository = MagicMock()
        repository.get_git_ref.side_effect = UnknownObjectException(
            404, {"message": "Not Found"}
        )

        GitHubHelper().delete_branch(repository, "repo-tools/test-1234567")

        repository.get_git_ref.assert_called_once_with("heads/repo-tools/test-1234567")

    def test_delete_branch_other_errors_raise(self):
        """Only a missing branch is ignored; any other failure still raises."""
        lookup_forbidden = MagicMock()
        lookup_forbidden.get_git_ref.side_effect = GithubException(403, {})
        delete_failed = MagicMock()
        delete_failed.get_git_ref.return_value.delete.side_effect = (
            UnknownObjectException(404, {})
        )

        for repository in (lookup_forbidden, delete_failed):
            with self.assertRaisesRegex(Exception, "Failed to delete branch"):
                GitHubHelper().delete_branch(repository, "repo-tools/test-1234567")

    def test_create_when_deleted_branch_is_still_reported(self):
        """
        Closing the old PR deletes its branch, but GitHub can still report the
        branch as existing right after. The new PR must be created anyway.
        """
        creator = PullRequestCreator(
            repo_root="/repo",
            branch_name="test",
            user_reviewers="",
            team_reviewers="",
            target_branch="master",
            commit_message="",
            pr_title="",
            pr_body="",
        )
        creator.repository = MagicMock()
        creator.repository.get_git_ref.side_effect = UnknownObjectException(404, {})
        creator.branch = "refs/heads/repo-tools/test-1234567"
        creator.updated_files_list = ["uv.lock"]

        with patch.object(creator, "_set_github_data"), patch.object(
            creator, "delete_old_pull_requests"
        ), patch.object(creator, "_create_new_branch") as create_branch, patch.object(
            creator, "_create_new_pull_request"
        ) as create_pull_request:
            creator.create(delete_old_pull_requests=True)

        creator.repository.get_git_ref.assert_called_once_with(
            "heads/repo-tools/test-1234567"
        )
        create_branch.assert_called_once_with()
        create_pull_request.assert_called_once_with()


class UpgradePythonRequirementsPullRequestTestCase(TestCase):
    """
    Test Case class for PR creator.
    """

    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.close_existing_pull_requests",
        return_value=[],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_github_instance",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.repo_from_remote",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_updated_files_list",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_current_commit",
        return_value="1234567",
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.branch_exists",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.update_list_of_files",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_pull_request"
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_branch",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator._get_user",
        return_value=Mock(name="fake name", login="fake login"),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.GitHubHelper.delete_branch",
        return_value=None,
    )
    def test_no_changes(
        self,
        delete_branch_mock,
        get_user_mock,
        create_branch_mock,
        create_pr_mock,
        update_files_mock,
        branch_exists_mock,
        current_commit_mock,
        modified_list_mock,
        repo_mock,
        authenticate_mock,
        close_existing_prs_mock,
    ):
        """
        Ensure a merge with no changes to db files will not result in any updates.
        """
        pull_request_creator = PullRequestCreator(
            "--repo_root=../../edx-platform",
            "upgrade-branch",
            [],
            [],
            "Upgrade python requirements",
            "Update python requirements",
            "make upgrade PR",
        )
        pull_request_creator.create(True)

        assert authenticate_mock.called
        assert repo_mock.called
        assert modified_list_mock.called
        assert not branch_exists_mock.called
        assert not create_branch_mock.called
        assert not update_files_mock.called
        assert not create_pr_mock.called

    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.close_existing_pull_requests",
        return_value=[],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_github_instance",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.repo_from_remote",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_updated_files_list",
        return_value=["requirements/edx/base.txt", "requirements/edx/coverage.txt"],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_current_commit",
        return_value="1234567",
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.branch_exists",
        return_value=False,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.update_list_of_files",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_pull_request"
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_branch",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator._get_user",
        return_value=Mock(name="fake name", login="fake login"),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.GitHubHelper.delete_branch",
        return_value=None,
    )
    def test_changes(
        self,
        delete_branch_mock,
        get_user_mock,
        create_branch_mock,
        create_pr_mock,
        update_files_mock,
        branch_exists_mock,
        current_commit_mock,
        modified_list_mock,
        repo_mock,
        authenticate_mock,
        close_existing_prs_mock,
    ):
        """
        Ensure a merge with no changes to db files will not result in any updates.
        """
        pull_request_creator = PullRequestCreator(
            "--repo_root=../../edx-platform",
            "upgrade-branch",
            [],
            [],
            "Upgrade python requirements",
            "Update python requirements",
            "make upgrade PR",
        )
        pull_request_creator.create(True)

        assert branch_exists_mock.called
        assert create_branch_mock.called
        self.assertEqual(create_branch_mock.call_count, 1)
        assert update_files_mock.called
        self.assertEqual(update_files_mock.call_count, 1)
        assert create_pr_mock.called

        create_pr_mock.title = "Python Requirements Update"
        create_pr_mock.diff_url = "/"
        create_pr_mock.repository.name = "repo-health-data"

        basepath = os.path.dirname(__file__)

        filepath = os.path.abspath(
            os.path.join(basepath, "pull_request_creator_test_data", "diff.txt")
        )
        with open(filepath, "r") as f:
            content = f.read().encode("utf-8")
            with patch("requests.get") as mock_request:
                mock_request.return_value.content = content
                mock_request.return_value.status_code = 200
                GitHubHelper().verify_upgrade_packages(create_pr_mock)
            assert create_pr_mock.create_issue_comment.called
            assert not delete_branch_mock.called

    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator._get_user",
        return_value=Mock(name="fake name", login="fake login"),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_github_instance",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.repo_from_remote",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_updated_files_list",
        return_value=["requirements/edx/base.txt", "requirements/edx/coverage.txt"],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_current_commit",
        return_value="1234567",
    )
    # all above this unused params, no need to interact with those mocks
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.branch_exists",
        return_value=False,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.update_list_of_files",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_pull_request"
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_branch",
        return_value=None,
    )
    @patch.dict(os.environ, {"GITHUB_OUTPUT": "/tmp/fake_github_output"})
    @patch("builtins.open", new_callable=mock_open)
    def test_outputs_url_on_success(
        self,
        mock_file,
        create_branch_mock,
        create_pr_mock,
        update_files_mock,
        branch_exists_mock,
        *args,
    ):
        """
        Ensure that a successful run outputs the URL consumable by github actions
        """
        pull_request_creator = PullRequestCreator(
            "--repo_root=../../edx-platform",
            "upgrade-branch",
            [],
            [],
            "Upgrade python requirements",
            "Update python requirements",
            "make upgrade PR",
            output_pr_url_for_github_action=True,
        )
        pull_request_creator.create(False)

        assert branch_exists_mock.called
        assert create_branch_mock.called
        self.assertEqual(create_branch_mock.call_count, 1)
        assert update_files_mock.called
        self.assertEqual(update_files_mock.call_count, 1)
        assert create_pr_mock.called

        mock_file.assert_called_once_with(
            "/tmp/fake_github_output", "a", encoding="utf-8"
        )
        handle = mock_file()
        all_writes = "".join(
            call_args[0][0] for call_args in handle.write.call_args_list
        )

        assert "generated_pr=" in all_writes, (
            f"Expected 'generated_pr=' in writes, but got: {all_writes}"
        )

    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.close_existing_pull_requests",
        return_value=[],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_github_instance",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.repo_from_remote",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_updated_files_list",
        return_value=["requirements/edx/base.txt", "requirements/edx/coverage.txt"],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_current_commit",
        return_value="1234567",
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.branch_exists",
        return_value=True,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.update_list_of_files",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_pull_request"
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_branch",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator._get_user",
        return_value=Mock(name="fake name", login="fake login"),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.GitHubHelper.delete_branch",
        return_value=None,
    )
    def test_branch_exists(
        self,
        delete_branch_mock,
        get_user_mock,
        create_branch_mock,
        create_pr_mock,
        update_files_mock,
        branch_exists_mock,
        current_commit_mock,
        modified_list_mock,
        repo_mock,
        authenticate_mock,
        close_existing_prs_mock,
    ):
        """
        Ensure if a branch exists and delete_old_pull_requests is set to False, then there are no updates.
        """
        pull_request_creator = PullRequestCreator(
            "--repo_root=../../edx-platform",
            "upgrade-branch",
            [],
            [],
            "Upgrade python requirements",
            "Update python requirements",
            "make upgrade PR",
        )
        pull_request_creator.create(False)

        assert branch_exists_mock.called
        assert not create_branch_mock.called
        assert not create_pr_mock.called
        assert not delete_branch_mock.called

    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.close_existing_pull_requests",
        return_value=[],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator._get_user",
        return_value=Mock(name="fake name", login="fake login"),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_github_instance",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.repo_from_remote",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_updated_files_list",
        return_value=["requirements/edx/base.txt", "requirements/edx/coverage.txt"],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_current_commit",
        return_value="1234567",
    )
    # all above this unused params, no need to interact with those mocks
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.branch_exists",
        return_value=True,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.update_list_of_files",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_pull_request"
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_branch",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.GitHubHelper.delete_branch",
        return_value=None,
    )
    def test_branch_deletion(
        self,
        create_branch_mock,
        create_pr_mock,
        update_files_mock,
        branch_exists_mock,
        delete_branch_mock,
        *args,
    ):
        """
        Ensure if a branch exists and delete_old_pull_requests is set, then branch is deleted
        before creating new PR.
        """
        pull_request_creator = PullRequestCreator(
            "--repo_root=../../edx-platform",
            "upgrade-branch",
            [],
            [],
            "Upgrade python requirements",
            "Update python requirements",
            "make upgrade PR",
            output_pr_url_for_github_action=True,
        )
        pull_request_creator.create(True)

        assert branch_exists_mock.called
        assert delete_branch_mock.called
        assert create_branch_mock.called
        assert update_files_mock.called
        assert create_pr_mock.called

    def test_compare_upgrade_difference_with_major_changes(self):
        pull_request = MagicMock()
        basepath = os.path.dirname(__file__)
        filepath = os.path.abspath(
            os.path.join(basepath, "pull_request_creator_test_data", "diff.txt")
        )
        with open(filepath, "r") as f:
            valid, suspicious = GitHubHelper().compare_pr_differnce(
                pull_request, f.read()
            )
            assert sorted(
                [
                    "certifi",
                    "chardet",
                    "filelock",
                    "pip-tools",
                    "platformdirs",
                    "pylint",
                    "virtualenv",
                ]
            ) == [g["name"] for g in valid]

            assert sorted(
                [
                    "cachetools",
                    "six",
                    "tox",
                    "pyproject-api",
                    "colorama",
                    "py",
                    "chardet",
                    "pyparsing",
                    "packaging",
                ]
            ) == [g["name"] for g in suspicious]

    def test_compare_upgrade_difference_with_minor_changes(self):
        pull_request = MagicMock()
        basepath = os.path.dirname(__file__)
        filepath = os.path.abspath(
            os.path.join(basepath, "pull_request_creator_test_data", "minor_diff.txt")
        )
        with open(filepath, "r") as f:
            valid, suspicious = GitHubHelper().compare_pr_differnce(
                pull_request, f.read()
            )
            assert sorted(["packaging"]) == [g["name"] for g in valid]

            assert sorted([]) == [g["name"] for g in suspicious]

    def test_check_automerge_variable_value(self):
        with patch("requests.get") as mock_request:
            mock_request.return_value.status_code = 200
            mock_request.return_value.json.return_value = {
                "name": "ENABLE_AUTOMERGE_FOR_DEPENDENCIES_PRS",
                "value": "True",
                "created_at": "2023-03-17T12:58:50Z",
                "updated_at": "2023-03-17T13:01:12Z",
            }
            self.assertTrue(
                GitHubHelper().check_automerge_variable_value(
                    "https://foo/bar/testrepo/pulls/1"
                )
            )

            # in case of false value of variable.
            mock_request.return_value.json.return_value = {
                "name": "ENABLE_AUTOMERGE_FOR_DEPENDENCIES_PRS",
                "value": "False",
                "created_at": "2023-03-17T12:58:50Z",
                "updated_at": "2023-03-17T13:01:12Z",
            }
            self.assertFalse(
                GitHubHelper().check_automerge_variable_value(
                    "https://foo/bar/testrepo/pulls/1"
                )
            )
            # in case of no variable exists.
            mock_request.return_value.status_code = 404
            mock_request.return_value.json.return_value = {
                "name": "ENABLE_AUTOMERGE_FOR_DEPENDENCIES_PRS",
                "value": "False",
                "created_at": "2023-03-17T12:58:50Z",
                "updated_at": "2023-03-17T13:01:12Z",
            }
            self.assertFalse(
                GitHubHelper().check_automerge_variable_value(
                    "https://foo/bar/testrepo/pulls/1"
                )
            )

    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.close_existing_pull_requests",
        return_value=[],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_github_instance",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.repo_from_remote",
        return_value=Mock(),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_updated_files_list",
        return_value=["requirements/edx/base.txt", "requirements/edx/coverage.txt"],
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.get_current_commit",
        return_value="1234567",
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.branch_exists",
        return_value=False,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.update_list_of_files",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_pull_request"
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator.github_helper.create_branch",
        return_value=None,
    )
    @patch(
        "edx_repo_tools.pull_request_creator.PullRequestCreator._get_user",
        return_value=Mock(name="fake name", login="fake login"),
    )
    @patch(
        "edx_repo_tools.pull_request_creator.GitHubHelper.delete_branch",
        return_value=None,
    )
    def test_changes_with_minor_versions_and_variable(
        self,
        delete_branch_mock,
        get_user_mock,
        create_branch_mock,
        create_pr_mock,
        update_files_mock,
        branch_exists_mock,
        current_commit_mock,
        modified_list_mock,
        repo_mock,
        authenticate_mock,
        close_existing_prs_mock,
    ):
        """
        Ensure a merge with no changes to db files will not result in any updates.
        """
        pull_request_creator = PullRequestCreator(
            "--repo_root=../../edx-platform",
            "upgrade-branch",
            [],
            [],
            "Upgrade python requirements",
            "Update python requirements",
            "make upgrade PR",
        )
        pull_request_creator.create(True)

        assert branch_exists_mock.called
        assert create_branch_mock.called
        self.assertEqual(create_branch_mock.call_count, 1)
        assert update_files_mock.called
        self.assertEqual(update_files_mock.call_count, 1)
        assert create_pr_mock.called

        create_pr_mock.title = "chore: Upgrade Python requirements"
        create_pr_mock.diff_url = "/"
        create_pr_mock.repository.name = "xblock-lti-consumer"

        basepath = os.path.dirname(__file__)

        filepath = os.path.abspath(
            os.path.join(basepath, "pull_request_creator_test_data", "minor_diff.txt")
        )
        with open(filepath, "r") as f:
            content = f.read().encode("utf-8")
            with patch("requests.get") as mock_request:
                mock_request.return_value.content = content
                mock_request.return_value.status_code = 200

                # in case of `check_automerge_variable_value` false value label will not added.
                with patch(
                    "edx_repo_tools.pull_request_creator.GitHubHelper.check_automerge_variable_value"
                ) as check_automerge_variable_value:
                    check_automerge_variable_value.return_value = False
                    GitHubHelper().verify_upgrade_packages(create_pr_mock)
                    assert not create_pr_mock.set_labels.called


class GitHubHelperUvLockTestCase(TestCase):
    """Test uv.lock file parsing methods in GitHubHelper."""

    def setUp(self):
        """Set up test fixtures."""
        with patch.dict(
            os.environ,
            {"GITHUB_TOKEN": "test-token", "GITHUB_USER_EMAIL": "test@example.com"},
        ):
            with patch("edx_repo_tools.pull_request_creator.Github"):
                self.helper = GitHubHelper()
                self.helper.repository = Mock()

    def _mock_repo_files(self, files):
        """
        Wire up the git tree and blob APIs so that every (ref, path) key in
        ``files`` reads back its value. A ref with no entry in ``files`` has no
        tree; a path missing from a ref that does is missing from its tree.
        """
        trees = {}
        blobs = {}

        for (ref, path), contents in files.items():
            directory, _, filename = path.rpartition("/")
            tree_ref = f"{ref}:{directory}" if directory else ref
            blob_sha = f"{tree_ref}/{filename}"
            trees.setdefault(tree_ref, []).append(Mock(path=filename, sha=blob_sha))
            blobs[blob_sha] = Mock(
                content=base64.b64encode(contents.encode()).decode()
            )

        def get_git_tree(ref):
            if ref not in trees:
                raise GithubException(404, {"message": "Not Found"}, None)
            return Mock(tree=trees[ref])

        self.helper.repository.get_git_tree.side_effect = get_git_tree
        self.helper.repository.get_git_blob.side_effect = lambda sha: blobs[sha]

    def _parse_locks(self, new_lock, old_lock=None):
        """
        Run ``_parse_uv`` on a PR whose head has ``new_lock`` as its uv.lock
        and whose base has ``old_lock``, or no uv.lock at all when that is None.
        """
        mock_pr = Mock()
        mock_pr.head.sha = "new-sha"
        mock_pr.base.sha = "old-sha"

        mock_file = Mock()
        mock_file.filename = "uv.lock"
        mock_pr.get_files.return_value = [mock_file]

        files = {("new-sha", "uv.lock"): new_lock}
        if old_lock is None:
            # The base ref has a tree, it just has no uv.lock in it yet.
            files[("old-sha", "requirements.txt")] = "django==3.2.0\n"
        else:
            files[("old-sha", "uv.lock")] = old_lock
        self._mock_repo_files(files)

        return self.helper._parse_uv(mock_pr)

    def test_parse_uv_basic_upgrade(self):
        """Test parsing uv.lock with basic package upgrade."""
        old_lock = """
[[package]]
name = "django"
version = "3.2.0"
"""
        new_lock = """
[[package]]
name = "django"
version = "3.2.5"
"""

        reqs = self._parse_locks(new_lock, old_lock)

        assert reqs == [
            {"name": "django", "old_version": "3.2.0", "new_version": "3.2.5"}
        ]

    def test_parse_uv_no_old_lock(self):
        """Test parsing uv.lock when old file doesn't exist (new migration)."""
        new_lock = """
[[package]]
name = "django"
version = "3.2.5"
"""

        reqs = self._parse_locks(new_lock)

        # All packages should be listed as new
        assert reqs == [
            {"name": "django", "old_version": None, "new_version": "3.2.5"}
        ]

    def test_parse_uv_not_in_pr(self):
        """Test parsing when uv.lock is not in the PR files."""
        mock_pr = Mock()
        mock_file = Mock()
        mock_file.filename = "requirements.txt"
        mock_pr.get_files.return_value = [mock_file]

        reqs = self.helper._parse_uv(mock_pr)

        assert reqs == {}

    def test_parse_uv_with_resolution_markers(self):
        """Test parsing uv.lock with resolution markers."""
        new_lock = """
[[package]]
name = "mypackage"
version = "1.0.0"
resolution-markers = ["python_version < '3.9'", "python_version >= '3.9'"]
"""

        reqs = self._parse_locks(new_lock)

        # One package, one row, however many markers it resolves under.
        assert reqs == [
            {"name": "mypackage", "old_version": None, "new_version": "1.0.0"}
        ]

    def test_parse_uv_multiple_versions_of_one_package(self):
        """
        A lock can hold several versions of one package when dependency
        groups resolve differently (a Django 4.2 / 5.2 tox matrix, say).
        Upgrading one of them must read as an upgrade of that one, not as a
        downgrade to the other.

        Trimmed from openedx/edx-submissions#395, where the bot reported
        django 5.2.17 -> 4.2.30 [DOWNGRADE] for what was 5.2.17 -> 5.2.19.
        """
        old_lock = """
[[package]]
name = "django"
version = "4.2.30"

[[package]]
name = "django"
version = "5.2.17"

[[package]]
name = "sphinx"
version = "9.1.0"
"""
        new_lock = """
[[package]]
name = "django"
version = "4.2.30"

[[package]]
name = "django"
version = "5.2.19"
resolution-markers = [
    "extra == 'group-15-edx-submissions-test'",
    "extra != 'group-15-edx-submissions-test'",
]

[[package]]
name = "sphinx"
version = "9.1.1"
resolution-markers = ["python_full_version < '3.13'"]

[[package]]
name = "sphinx"
version = "9.2.0"
resolution-markers = ["python_full_version >= '3.13'"]
"""

        reqs = self._parse_locks(new_lock, old_lock)

        assert reqs == [
            {"name": "django", "old_version": "5.2.17", "new_version": "5.2.19"},
            {"name": "sphinx", "old_version": "9.1.0", "new_version": "9.1.1"},
            {"name": "sphinx", "old_version": None, "new_version": "9.2.0"},
        ]

    def test_parse_uv_version_dropped(self):
        """Dropping one of two versions of a package reads as a removal."""
        old_lock = """
[[package]]
name = "django"
version = "4.2.30"

[[package]]
name = "django"
version = "5.2.17"
"""
        new_lock = """
[[package]]
name = "django"
version = "5.2.17"
"""

        reqs = self._parse_locks(new_lock, old_lock)

        assert reqs == [
            {"name": "django", "old_version": "4.2.30", "new_version": None}
        ]

    def test_get_file_contents_in_a_subdirectory(self):
        """Test reading a file that isn't at the root of the repository."""
        self._mock_repo_files(
            {("some-sha", "requirements/edx-sandbox/uv.lock"): "version = 1\n"}
        )

        contents = self.helper._get_file_contents(
            "requirements/edx-sandbox/uv.lock", "some-sha"
        )

        assert contents == "version = 1\n"
        self.helper.repository.get_git_tree.assert_called_once_with(
            "some-sha:requirements/edx-sandbox"
        )

    def test_get_file_contents_missing_file(self):
        """Test reading a file that isn't in the tree at that ref."""
        self._mock_repo_files({("some-sha", "requirements.txt"): "django==3.2.0\n"})

        with self.assertRaises(GithubException) as raised:
            self.helper._get_file_contents("uv.lock", "some-sha")

        assert raised.exception.status == 404

    def test_uv_lock_versions_skips_own_package(self):
        """The project's own package has no version and is left out."""
        packages = [
            {"name": "myproject"},  # No version field
            {"name": "dependency", "version": "1.0.0"},
        ]

        versions = self.helper._uv_lock_versions(packages)

        assert versions == {"dependency": [((), "1.0.0")]}

    def test_parse_uv_downgrade_on_one_fork_with_stable_markers(self):
        """
        When both locks carry the same markers, each fork is compared with
        itself.  Sorting the versions would pair 5.2.1 -> 5.2.2 and
        5.2.3 -> 5.2.4 and hide that the py<3.13 fork went 5.2.3 -> 5.2.2.
        """
        old_lock = """
[[package]]
name = "django"
version = "5.2.3"
resolution-markers = ["python_full_version < '3.13'"]

[[package]]
name = "django"
version = "5.2.1"
resolution-markers = ["python_full_version >= '3.13'"]
"""
        new_lock = """
[[package]]
name = "django"
version = "5.2.2"
resolution-markers = ["python_full_version < '3.13'"]

[[package]]
name = "django"
version = "5.2.4"
resolution-markers = ["python_full_version >= '3.13'"]
"""

        reqs = self._parse_locks(new_lock, old_lock)

        assert reqs == [
            {"name": "django", "old_version": "5.2.3", "new_version": "5.2.2"},
            {"name": "django", "old_version": "5.2.1", "new_version": "5.2.4"},
        ]

    def test_parse_uv_unchanged_fork_with_stable_markers(self):
        """A fork whose version did not change gets no row."""
        old_lock = """
[[package]]
name = "sphinx"
version = "9.1.0"
resolution-markers = ["python_full_version < '3.13'"]

[[package]]
name = "sphinx"
version = "9.2.0"
resolution-markers = ["python_full_version >= '3.13'"]
"""
        new_lock = """
[[package]]
name = "sphinx"
version = "9.1.0"
resolution-markers = ["python_full_version < '3.13'"]

[[package]]
name = "sphinx"
version = "9.2.1"
resolution-markers = ["python_full_version >= '3.13'"]
"""

        reqs = self._parse_locks(new_lock, old_lock)

        assert reqs == [
            {"name": "sphinx", "old_version": "9.2.0", "new_version": "9.2.1"},
        ]
