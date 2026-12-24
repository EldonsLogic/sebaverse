"""The loopback preview must release idle preconnections without consuming any HTTP bytes."""
import socket
import unittest
from unittest.mock import patch
from wsgiref.simple_server import WSGIRequestHandler

from tools.run_teaching_alpha import PreviewHandler


class PreviewTests(unittest.TestCase):
    def test_idle_connection_yields_without_dispatch(self):
        server, client = socket.socketpair()
        with server, client, patch.object(WSGIRequestHandler, 'handle') as dispatch:
            PreviewHandler(server, ('127.0.0.1', 0), object())
            dispatch.assert_not_called()

    def test_first_byte_remains_available_with_active_timeout(self):
        server, client = socket.socketpair()
        with server, client, patch.object(WSGIRequestHandler, 'handle') as dispatch:
            client.sendall(b'G')
            PreviewHandler(server, ('127.0.0.1', 0), object())
            dispatch.assert_called_once_with()
            self.assertEqual(server.gettimeout(), 5)
            self.assertEqual(server.recv(1), b'G')
