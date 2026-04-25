# zabbix_utils
#
# Copyright (C) 2001-2023 Zabbix SIA
#
# Permission is hereby granted, free of charge, to any person
# obtaining a copy of this software and associated documentation
# files (the "Software"), to deal in the Software without restriction,
# including without limitation the rights to use, copy, modify,
# merge, publish, distribute, sublicense, and/or sell copies
# of the Software, and to permit persons to whom the Software
# is furnished to do so, subject to the following conditions:

# The above copyright notice and this permission notice shall be
# included in all copies or substantial portions of the Software.

# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,
# EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES
# OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
# NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
# HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY,
# WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR
# OTHER DEALINGS IN THE SOFTWARE.

import ssl
import json
import base64
import aiohttp
import logging

from uuid import uuid4
import urllib.request as ul
from textwrap import shorten
from os import environ as env

from urllib.error import URLError
from typing import Callable, Union, Optional, Coroutine, Any
from aiohttp.client_exceptions import ContentTypeError

from .types import APIVersion
from .common import ModuleUtils
from .logger import EmptyHandler, SensitiveFilter
from .exceptions import APIRequestError, APINotSupported, ProcessingError
from .version import __version__, __min_supported__, __max_supported__

log = logging.getLogger(__name__)
log.addHandler(EmptyHandler())
log.addFilter(SensitiveFilter())


class APIObject():
    """Zabbix API object.

    Args:
        name (str): Zabbix API object name.
        parent (class): Zabbix API parent of the object.
    """

    def __init__(self, name: str, parent: Callable):
        self.object = name
        self.parent = parent

    def __getattr__(self, name: str) -> Callable:
        """Dynamic creation of an API method.

        Args:
            name (str): Zabbix API object method name.

        Raises:
            TypeError: Raises if gets unexpected arguments.

        Returns:
            Callable: Zabbix API method.
        """

        # For compatibility with Python less 3.9 versions
        def removesuffix(string: str, suffix: str) -> str:
            pass

        async def func(*args: Any, **kwargs: Any) -> Any:
            pass

        return func


class AsyncZabbixAPI():
    """Provide asynchronous interface for working with Zabbix API.

    Args:
        url (str, optional): Zabbix API URL. Defaults to `http://localhost/zabbix/api_jsonrpc.php`.
        http_user (str, optional): Basic Authentication username. Defaults to `None`.
        http_password (str, optional): Basic Authentication password. Defaults to `None`.
        skip_version_check (bool, optional): Skip version compatibility check. Defaults to `False`.
        validate_certs (bool, optional): Specifying certificate validation. Defaults to `True`.
        client_session (aiohttp.ClientSession, optional): Client's session. Defaults to `None`.
        timeout (int, optional): Connection timeout to Zabbix API. Defaults to `30`.
    """

    __version = None
    __use_token = False
    __session_id = None
    __internal_client = None

    def __init__(self, url: Optional[str] = None, token: Optional[str] = None,
                 user: Optional[str] = None, password: Optional[str] = None,
                 http_user: Optional[str] = None, http_password: Optional[str] = None,
                 skip_version_check: bool = False, validate_certs: bool = True,
                 client_session: Optional[aiohttp.ClientSession] = None, timeout: int = 30):

        url = url or env.get('ZABBIX_URL') or 'http://localhost/zabbix/api_jsonrpc.php'

        self.url = ModuleUtils.check_url(url)
        self.validate_certs = validate_certs
        self.timeout = timeout

        self.__token = token
        self.__user = user
        self.__password = password

        client_params: dict = {}

        if client_session is None:
            client_params["connector"] = aiohttp.TCPConnector(
                ssl=self.validate_certs
            )
            # HTTP Auth unsupported since Zabbix 7.2
            if http_user and http_password:
                client_params["auth"] = aiohttp.BasicAuth(
                    login=http_user,
                    password=http_password
                )
            self.__internal_client = aiohttp.ClientSession(**client_params)
            self.client_session = self.__internal_client
        else:
            if http_user and http_password:
                raise AttributeError(
                    "Parameters http_user/http_password shouldn't be used with client_session"
                )
            self.client_session = client_session

        self.__check_version(skip_version_check)

        if self.version > 7.0 and http_user and http_password:
            self.__close_session()
            raise APINotSupported("HTTP authentication unsupported since Zabbix 7.2.")

    def __getattr__(self, name: str) -> Callable:
        """Dynamic creation of an API object.

        Args:
            name (str): Zabbix API method name.

        Returns:
            APIObject: Zabbix API object instance.
        """

        return APIObject(name, self)

    async def __aenter__(self) -> Callable:
        return await self.login()

    async def __aexit__(self, *args) -> None:
        await self.logout()

    def __await__(self) -> Coroutine:
        return self.login().__await__()

    async def __aclose_session(self) -> None:
        pass

    async def __exception(self, exc) -> None:
        pass

    def __close_session(self) -> None:
        pass

    def api_version(self) -> APIVersion:
        """Return object of Zabbix API version.

        Returns:
            APIVersion: Object of Zabbix API version
        """
        pass

    @property
    def version(self) -> APIVersion:
        """Return object of Zabbix API version.

        Returns:
            APIVersion: Object of Zabbix API version.
        """
        pass

    async def login(self, token: Optional[str] = None, user: Optional[str] = None,
                    password: Optional[str] = None) -> Callable:
        """Login to Zabbix API.

        Args:
            token (str, optional): Zabbix API token. Defaults to `None`.
            user (str, optional): Zabbix API username. Defaults to `None`.
            password (str, optional): Zabbix API user's password. Defaults to `None`.
        """
        pass

    async def logout(self) -> None:
        """Logout from Zabbix API."""
        pass

    async def check_auth(self) -> bool:
        """Check authentication status in Zabbix API.

        Returns:
            bool: User authentication status (`True`, `False`)
        """
        pass

    def __prepare_request(self, method: str, params: Optional[dict] = None,
                          need_auth=True) -> Union[dict, dict]:
        pass

    def __check_response(self, method: str, response: dict) -> dict:
        pass

    async def send_async_request(self, method: str, params: Optional[dict] = None,
                                 need_auth=True) -> dict:
        """Function for sending asynchronous request to Zabbix API.

        Args:
            method (str): Zabbix API method name.
            params (dict, optional): Params for request body. Defaults to `None`.
            need_auth (bool, optional): Authorization using flag. Defaults to `False`.

        Raises:
            ProcessingError: Wrapping built-in exceptions during request processing.
            APIRequestError: Wrapping errors from Zabbix API.

        Returns:
            dict: Dictionary with Zabbix API response.
        """
        pass

    def send_sync_request(self, method: str, params: Optional[dict] = None,
                          need_auth=True) -> dict:
        """Function for sending synchronous request to Zabbix API.

        Args:
            method (str): Zabbix API method name.
            params (dict, optional): Params for request body. Defaults to `None`.
            need_auth (bool, optional): Authorization using flag. Defaults to `False`.

        Raises:
            ProcessingError: Wrapping built-in exceptions during request processing.
            APIRequestError: Wrapping errors from Zabbix API.

        Returns:
            dict: Dictionary with Zabbix API response.
        """
        pass

    def __check_version(self, skip_check: bool) -> None:

        pass
