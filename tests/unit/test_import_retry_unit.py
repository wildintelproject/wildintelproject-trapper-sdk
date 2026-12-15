"""An import is not sent again when the server may have processed it already."""
import httpx
import pytest

from trapper_client.retry_utils import retrying_for_chunk_upload


def _calls(error, **kwargs):
    count = {"n": 0}

    def fn():
        count["n"] += 1
        raise error

    with pytest.raises(type(error)):
        retrying_for_chunk_upload(3, 0.001, 0.002, **kwargs)(fn)
    return count["n"]


@pytest.mark.parametrize("error", [httpx.ReadTimeout("t"), httpx.ReadError("r"), httpx.RemoteProtocolError("p"),
                                   httpx.WriteError("w")])
def test_an_unknown_outcome_is_not_retried_by_default(error):
    assert _calls(error) == 1
    assert _calls(error, ambiguous=True) == 3


@pytest.mark.parametrize("error", [httpx.ConnectError("c"), httpx.ConnectTimeout("t"), httpx.PoolTimeout("p")])
def test_a_request_never_sent_is_retried(error):
    assert _calls(error) == 3
