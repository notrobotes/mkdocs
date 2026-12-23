#!/usr/bin/env python

import io
import unittest
from pathlib import Path
from unittest import mock

from click.testing import CliRunner

from mkdocs.__main__ import cli
from mkdocs.commands.serve import serve
from mkdocs.tests.base import change_dir, tempdir


class Stdin(io.BytesIO):
    name = '<stdin>'

    def seek(self, offset, whence=0):
        raise io.UnsupportedOperation('not seekable')


def simulate_rebuilds(server):
    def rebuild(**kwargs):
        builder = server.call_args.kwargs['builder']
        builder()
        builder()

    server.return_value.serve.side_effect = rebuild


@mock.patch('mkdocs.commands.serve.build')
@mock.patch('mkdocs.commands.serve.LiveReloadServer')
class ServeTests(unittest.TestCase):
    @tempdir({'docs/index.md': '', 'base.yml': 'site_name: Inherited'})
    def test_rebuild_from_stdin(self, project, server, build):
        simulate_rebuilds(server)
        with change_dir(project), mock.patch('mkdocs.__main__._enable_warnings'):
            result = CliRunner().invoke(
                cli, ['serve', '-f', '-'], input=Stdin(b'INHERIT: base.yml'), catch_exceptions=False
            )
        self.assertEqual(result.exit_code, 0, result.output)
        names = [call.args[0].site_name for call in build.call_args_list]
        self.assertEqual(names, ['Inherited'] * 3)
        server.return_value.watch.assert_called_once_with(str(Path(project, 'docs').resolve()))

    @tempdir()
    def test_rebuild_from_bytes(self, docs_dir, server, build):
        simulate_rebuilds(server)
        stream = io.BytesIO(b'site_name: Example')
        serve(config_file=stream, docs_dir=docs_dir)
        self.assertTrue(stream.closed)
        configs = [call.args[0] for call in build.call_args_list]
        self.assertEqual([config.site_name for config in configs], ['Example'] * 3)
        self.assertIsNot(configs[0], configs[1])
        server.return_value.watch.assert_called_once_with(docs_dir)

    @tempdir(['docs/index.md'])
    def test_rebuild_from_file(self, project, server, build):
        path = Path(project, 'custom.yml')

        def rebuild(**kwargs):
            path.write_text('site_name: Updated')
            server.call_args.kwargs['builder']()

        server.return_value.serve.side_effect = rebuild
        for use_path in (False, True):
            with self.subTest(use_path=use_path):
                path.write_text('site_name: Original')
                serve(config_file=str(path) if use_path else path.open('rb'))
                server.return_value.watch.assert_any_call(str(path))
                names = [call.args[0].site_name for call in build.call_args_list]
                self.assertEqual(names, ['Original', 'Updated'])
                server.reset_mock()
                build.reset_mock()
