#!/usr/bin/env python3
"""Setup GitHub branch protection rules for App repositories."""

import os
import sys
from typing import Any

try:
    import requests
except ImportError:
    print("Please install requests: pip install requests")
    sys.exit(1)


def setup_branch_protection(
    owner: str,
    repo: str,
    token: str,
    branch: str,
    config: dict[str, Any],
) -> None:
    """Configure branch protection rules.

    Args:
        owner: GitHub owner/organization
        repo: Repository name
        token: GitHub personal access token
        branch: Branch name to protect
        config: Protection configuration
    """
    url = f"https://api.github.com/repos/{owner}/{repo}/branches/{branch}/protection"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json",
    }

    response = requests.put(url, json=config, headers=headers)
    response.raise_for_status()
    print(f"✅ Successfully configured protection for {branch}")


def main() -> None:
    """Main function to set up branch protection."""
    # Get GitHub token from environment
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Please set GITHUB_TOKEN environment variable")
        sys.exit(1)

    # Get repository information
    repo_full = os.environ.get("GITHUB_REPOSITORY")
    if repo_full:
        owner, repo = repo_full.split("/")
    else:
        owner = input("Enter GitHub owner/organization: ")
        repo = input("Enter repository name: ")

    # Branch protection configurations
    configs = {
        "development": {
            "required_status_checks": {
                "strict": True,
                "contexts": [
                    "test-and-deploy / test-and-deploy",
                    "SonarCloud Code Analysis",
                ],
            },
            "enforce_admins": False,
            "required_pull_request_reviews": {
                "dismissal_restrictions": {},
                "dismiss_stale_reviews": True,
                "require_code_owner_reviews": False,
                "required_approving_review_count": 1,
                "require_last_push_approval": False,
            },
            "restrictions": None,
            "allow_force_pushes": False,
            "allow_deletions": False,
            "block_creations": False,
            "required_conversation_resolution": True,
            "lock_branch": False,
            "allow_fork_syncing": False,
        },
        "testing": {
            "required_status_checks": {
                "strict": True,
                "contexts": [
                    "test-and-deploy / test-and-deploy",
                    "SonarCloud Code Analysis",
                    "CodeRabbit Review",
                ],
            },
            "enforce_admins": False,
            "required_pull_request_reviews": {
                "dismissal_restrictions": {},
                "dismiss_stale_reviews": True,
                "require_code_owner_reviews": True,
                "required_approving_review_count": 2,
                "require_last_push_approval": True,
            },
            "restrictions": None,
            "allow_force_pushes": False,
            "allow_deletions": False,
            "block_creations": False,
            "required_conversation_resolution": True,
            "lock_branch": False,
            "allow_fork_syncing": False,
        },
        "demo": {
            "required_status_checks": {
                "strict": True,
                "contexts": [
                    "test-and-deploy / test-and-deploy",
                    "SonarCloud Code Analysis",
                    "CodeRabbit Review",
                ],
            },
            "enforce_admins": False,
            "required_pull_request_reviews": {
                "dismissal_restrictions": {
                    "users": [],
                    "teams": ["platform-team"],
                },
                "dismiss_stale_reviews": True,
                "require_code_owner_reviews": True,
                "required_approving_review_count": 2,
                "require_last_push_approval": True,
            },
            "restrictions": None,
            "allow_force_pushes": False,
            "allow_deletions": False,
            "block_creations": False,
            "required_conversation_resolution": True,
            "lock_branch": False,
            "allow_fork_syncing": False,
        },
        "production": {
            "required_status_checks": {
                "strict": True,
                "contexts": [
                    "test-and-deploy / test-and-deploy",
                    "SonarCloud Code Analysis",
                    "CodeRabbit Review",
                    "Security Scan",
                ],
            },
            "enforce_admins": True,
            "required_pull_request_reviews": {
                "dismissal_restrictions": {
                    "users": [],
                    "teams": ["platform-team", "security-team"],
                },
                "dismiss_stale_reviews": True,
                "require_code_owner_reviews": True,
                "required_approving_review_count": 3,
                "require_last_push_approval": True,
            },
            "restrictions": {
                "users": [],
                "teams": ["platform-team"],
                "apps": [],
            },
            "allow_force_pushes": False,
            "allow_deletions": False,
            "block_creations": False,
            "required_conversation_resolution": True,
            "lock_branch": False,
            "allow_fork_syncing": False,
        },
    }

    # Apply protection to each branch
    for branch_name, config in configs.items():
        print(f"\nConfiguring {branch_name} branch...")
        setup_branch_protection(owner, repo, token, branch_name, config)

    print("\n✨ Branch protection setup complete!")
    print("\nProtection levels:")
    print("- development: 1 review, basic checks")
    print("- testing: 2 reviews, code owners, all checks")
    print("- demo: 2 reviews, platform team dismissal, all checks")
    print("- production: 3 reviews, admin enforcement, security scan")


if __name__ == "__main__":
    main()
