#!/usr/bin/env python3

#   Copyright 2015 WebAssembly Community Group participants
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

import argparse
import os
import re
import subprocess
import sys

from release_util import (
    RELEASE_DEPS_FILE,
    FetchEmscriptenVersion,
    GetTaggedReleaseVersion,
    ParseDepsVars,
    VerifyEmscriptenVersion,
)

script_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(script_dir)

top_comment = '''\
#
# IMPORTANT: This file is a copy the DEPS file that exists in order to trigger
# the release builds to produce an official LTO build to be part of a release.
# Each time this file changes the builders will produce an LTO SDK build.
#
# IMPORTANT: This file is (mostly) updated by running the
# src/create_release_candidate.py script which will overwrite with a copy of the
# DEPS file from a particular point in time. See src/create_release_candidate.py
# for more on this.
#
# VERSION: %s
'''


def run(cmd, capture_output=False):
    try:
        return subprocess.run(cmd, cwd=root_dir, capture_output=capture_output,
                              text=True, check=True).stdout
    except subprocess.CalledProcessError as e:
        print('Command failed: ' + ' '.join(cmd))
        print(e.stdout)
        print(e.stderr)
        raise


def modify_deps_file(content, version):
    # Insert `top_comment` after the initial copyright comment
    pos = content.find('\n\n')
    assert pos != -1
    pos += 1
    return content[:pos] + (top_comment % version) + content[pos:]


def create_cl(source_rev, tag, dry_run, force=False):
    if run(['git', 'status', '--porcelain', '--untracked-files=no']):
        print('tree is not clean')
        return 1

    # Read DEPS from source_rev and check emscripten-version.txt before
    # modifying DEPS.tagged-release or creating a branch.
    raw_deps = run(['git', 'show', f'{source_rev}:DEPS'], capture_output=True)
    deps_vars = ParseDepsVars(raw_deps)
    emscripten_url = deps_vars['emscripten_url']
    emscripten_rev = deps_vars['emscripten_revision']
    try:
        actual_version = FetchEmscriptenVersion(root_dir, emscripten_url, emscripten_rev)
        VerifyEmscriptenVersion(tag, actual_version, allow_released=False)
    except (RuntimeError, ValueError) as e:
        if not force:
            print(f'Error: {e}', file=sys.stderr)
            print('Pass --force to override.', file=sys.stderr)
            return 1
        print(f'Warning: {e}', file=sys.stderr)

    # Copy DEPS from source_rev to DEPS.tagged-release
    deps = modify_deps_file(raw_deps, tag)
    with open(os.path.join(root_dir, RELEASE_DEPS_FILE), 'w') as f:
        f.write(deps)

    if dry_run:
        return 0

    # Create a new git branch
    branch_name = f'version_{tag}_rc'
    run(['git', 'checkout', '-b', branch_name])

    run(['git', 'add', '-u', RELEASE_DEPS_FILE])
    message = f'Version {tag} RC\n\nDEPS from revision {source_rev}\n'
    message += 'This CL was created by src/create_release_candidate.py'
    run(['git', 'commit', '-m', message])
    reviewers = 'dschuff@chromium.org,sbc@chromium.org,azakai@google.com'
    run(['git', 'cl', 'upload', '--send-mail', '-r', reviewers])
    return 0


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument('-r', '--revision', help='git revision to use for release')
    parser.add_argument('-n', '--dry-run', action='store_true',
                        help='update DEPS.tagged-release but do not commit changes or upload them')
    parser.add_argument('-f', '--force', action='store_true',
                        help='create RC even if emscripten-version.txt does not match')
    parser.add_argument('version', help='emscripten version (e.g. 3.1.66)', nargs='?')
    args = parser.parse_args(argv)
    if not args.version:
        try:
            version = GetTaggedReleaseVersion()
        except ValueError as e:
            print(f'no version specified and failed to parse version: {e}', file=sys.stderr)
            return 1
        version = [int(v) for v in version.split('.')]
        version[-1] += 1
        args.version = '.'.join(str(v) for v in version)
    tag = args.version
    if not re.fullmatch(r'\d+\.\d+\.\d+', tag):
        print(f'invalid version {tag!r}, expected X.Y.Z', file=sys.stderr)
        return 1
    source_rev = args.revision
    if not source_rev:
        source_rev = run(['git', 'rev-parse', 'HEAD'], True).strip()
    return create_cl(source_rev, tag, args.dry_run, force=args.force)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
