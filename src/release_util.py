#   Copyright 2026 WebAssembly Community Group participants
#
#   Licensed under the Apache License, Version 2.0 (the "License");
#   you may not use this file except in compliance with the License.
#   You may obtain a copy of the License at
#
#       http://www.apache.org/licenses/LICENSE-2.0
#
#   Unless required by applicable law or agreed to in writing, software
#   distributed under the License is distributed on an "AS IS" BASIS,
#   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#   See the License for the specific language governing permissions and
#   limitations under the License.

"""Helpers for tagged release metadata and version verification."""

import base64
import os
import re
import subprocess
import urllib.error
import urllib.request

import work_dirs

RELEASE_DEPS_FILE = 'DEPS.tagged-release'


def GetTaggedReleaseDepsPath():
    """Return the path to DEPS.tagged-release in the sync root."""
    return os.path.join(work_dirs.GetSync(), RELEASE_DEPS_FILE)


def GetTaggedReleaseVersion():
    """Return the X.Y.Z version declared in DEPS.tagged-release."""
    deps_file = GetTaggedReleaseDepsPath()
    with open(deps_file) as f:
        content = f.read()
    match = re.search(r'^# VERSION:\s*(\d+\.\d+\.\d+)\s*$', content, re.MULTILINE)
    if not match:
        raise ValueError(f'Could not parse # VERSION from {deps_file}')
    return match.group(1)


def ParseDepsVars(deps_content):
    """Evaluate a DEPS file string and return its `vars` dictionary."""
    def var(_x):
        return ''

    globals_dict = {'Var': var, 'Str': str}
    exec(deps_content, globals_dict)
    return globals_dict['vars']


def ReadEmscriptenVersionFile(version_file):
    """Read and normalize the version string from an emscripten-version.txt file."""
    with open(version_file) as f:
        return f.read().strip().strip('"')


def FetchEmscriptenVersion(root_dir, emscripten_url, emscripten_rev):
    """Return emscripten-version.txt at `emscripten_rev` from local git or Gitiles."""
    emscripten_dir = os.path.join(root_dir, 'emscripten')
    if os.path.exists(os.path.join(emscripten_dir, '.git')):
        result = subprocess.run(
            ['git', 'show', f'{emscripten_rev}:emscripten-version.txt'],
            cwd=emscripten_dir,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout.strip().strip('"')

    base_url = emscripten_url.removesuffix('.git').rstrip('/')
    url = f'{base_url}/+/{emscripten_rev}/emscripten-version.txt?format=TEXT'
    try:
        with urllib.request.urlopen(url, timeout=30) as response:
            encoded = response.read()
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError(f'Failed to fetch {url}: {e}') from e
    return base64.b64decode(encoded).decode('utf-8').strip().strip('"')


def VerifyEmscriptenVersion(expected_version, actual_version, allow_released=False):
    """Ensure `actual_version` matches `expected_version`-git (or `expected_version`)."""
    expected_git = f'{expected_version}-git'
    allowed = (expected_git, expected_version) if allow_released else (expected_git,)
    if actual_version not in allowed:
        raise ValueError(
            f'Version mismatch: {RELEASE_DEPS_FILE} specifies {expected_version} '
            f'(expecting {expected_git}), but emscripten-version.txt has {actual_version!r}',
        )


def VerifyAndUpdateReleaseVersion(version_file, update=True):
    """Verify `version_file` matches DEPS.tagged-release, stripping `-git` by default."""
    expected_version = GetTaggedReleaseVersion()
    actual_version = ReadEmscriptenVersionFile(version_file)
    VerifyEmscriptenVersion(expected_version, actual_version, allow_released=update)

    if update and actual_version != expected_version:
        print(f'Updating {version_file} to {expected_version}')
        with open(version_file, 'w') as f:
            f.write(f'{expected_version}\n')
    return expected_version
