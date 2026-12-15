"""Regression checks for the single-app migration. No live credentials required."""
import unittest

from build import VERSION, build


class DeploymentTest(unittest.TestCase):
    def setUp(self):
        self.ip = '192.0.2.10'
        self.root = '/mnt/pool/drive'
        configs = build(self.ip, self.root, '3101:3101', 'a' * 64)
        self.assertEqual(list(configs), ['od-hub'])
        self.app = configs['od-hub']

    def test_portals_and_ports(self):
        self.assertIn('v' + VERSION, self.app['x-notes'])
        self.assertEqual([(p['host'], p['port'], p['path']) for p in self.app['x-portals']],
                         [(self.ip, 18444, '/'), (self.ip, 18445, '/password')])
        services = self.app['services']
        self.assertEqual(services['settings']['ports'], [self.ip + ':18445:8445'])
        self.assertCountEqual(services['hub']['ports'],
                              [self.ip + ':18444:8444', self.ip + ':18443:8443'])

    def test_mount_boundaries(self):
        services = self.app['services']
        settings = services['settings']
        self.assertEqual(settings['networks'], ['settings'])
        self.assertNotIn('settings', services['hub'].get('networks', ['default']))
        self.assertEqual(services['hub']['volumes'][1]['source'], self.root)
        self.assertEqual({v['target']: (v['source'], v['read_only']) for v in settings['volumes']}, {
            '/policy': (self.root + '/private/hub-auth', False),
            '/tls/cert.pem': (self.root + '/private/cert.pem', True),
            '/tls/key.pem': (self.root + '/private/key.pem', True),
        })


if __name__ == '__main__':
    unittest.main()
