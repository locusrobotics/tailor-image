import subprocess
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tailor_image import create_image


class RegistryCacheTest(unittest.TestCase):
    tag = 'registry.example/repo:tailor-image-dev-jammy-main'

    def setUp(self):
        self.commands = []

    def build(self, name='dev', publish=True, invalidate_cache=False, fail=False):
        recipe = dict(distro='humble', build_type='docker', package='recipes',
                      provision_file='docker.yaml', username='user', password='dummy',
                      ansible_command='ansible-playbook', extra_arguments_ansible='')
        configs = [{'common': {'apt_region': 'us-east-1', 'apt_repo': 'apt'}},
                   {'images': {name: recipe}}]

        def run(cmd, **kwargs):
            self.commands.append(cmd)
            if fail and cmd[:3] == ['docker', 'buildx', 'build']:
                raise subprocess.CalledProcessError(1, cmd)
            return Mock(stdout=b'token')

        with patch.dict(create_image.os.environ, BUNDLE_ROOT='/bundle', AWS_ACCESS_KEY_ID='dummy',
                        AWS_SECRET_ACCESS_KEY='dummy'), \
                patch.object(create_image.os, 'chdir'), patch.object(Path, 'open'), \
                patch.object(create_image.yaml, 'safe_load', side_effect=configs), \
                patch.object(create_image, 'source_file', return_value={}), \
                patch.object(create_image, 'find_package', return_value='file'), \
                patch.object(create_image, 'run_command', side_effect=run):
            create_image.create_image(
                name=name, distribution='jammy', apt_repo='apt', release_label='main',
                flavour='dev', organization='org', docker_registry='https://registry.example/repo',
                rosdistro_path=Path('rosdistro'), timestamp='20260101.000000',
                publish=publish, invalidate_cache=invalidate_cache)

    def command(self, *prefix):
        matches = [cmd for cmd in self.commands if cmd[:len(prefix)] == list(prefix)]
        self.assertEqual(len(matches), 1, prefix)
        return matches[0]

    def assert_builder_lifecycle(self):
        build = self.command('docker', 'buildx', 'build')
        builder = build[build.index('--builder') + 1]
        create = self.command('docker', 'buildx', 'create')
        self.assertEqual(create[create.index('--name') + 1], builder)
        remove = ['docker', 'buildx', 'rm', builder]
        self.assertLess(self.commands.index(create), self.commands.index(build))
        self.assertLess(self.commands.index(self.command('docker', 'login')), self.commands.index(build))
        self.assertLess(self.commands.index(build), self.commands.index(remove))
        self.assertLess(self.commands.index(remove), self.commands.index(self.command('docker', 'logout')))
        return build

    def test_published_dev_uses_registry_cache(self):
        self.build()
        build = self.assert_builder_lifecycle()
        self.assertIn('--load', build)
        self.assertIn('--pull', build)
        self.assertNotIn('--no-cache', build)
        for flag in ('--cache-from', '--cache-to'):
            options = build[build.index(flag) + 1].split(',')
            self.assertIn('type=registry', options)
            self.assertIn(f'ref={self.tag}-cache', options)
        self.assertIn(['docker', 'push', self.tag], self.commands)

    def test_invalidation_refreshes_cache_without_importing(self):
        self.build(invalidate_cache=True)
        build = self.command('docker', 'buildx', 'build')
        self.assertIn('--no-cache', build)
        self.assertNotIn('--cache-from', build)
        self.assertIn(f'ref={self.tag}-cache', build[build.index('--cache-to') + 1].split(','))

    def test_failed_build_removes_builder_and_logs_out_without_push(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.build(fail=True)
        self.assert_builder_lifecycle()
        self.assertFalse(any(cmd[:2] == ['docker', 'push'] for cmd in self.commands))

    def test_unpublished_test_image_uses_plain_docker_build(self):
        self.build(name='test', publish=False)
        build = self.command('docker', 'build')
        self.assertNotIn('--cache-from', build)
        self.assertNotIn('--cache-to', build)
        self.assertFalse(any(cmd[:2] in (['docker', 'buildx'], ['docker', 'login']) for cmd in self.commands))
