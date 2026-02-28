if __name__ == '__main__':
    __package__ = 'projects.rtmp_server'
    
import streamlit as st
import streamlit_canary as sc
from lk_utils import timestamp
from lk_utils import xpath
from .server import SimpleRTMPServer


def main() -> None:
    st.set_page_config('RTMP Server')
    
    if st.button('Make link'):
        session['new_link'] = _make_link()
    st.code(session['new_link'])


def _make_link() -> str:
    return 'rtmp://{}:{}/test/{}'.format(
        session['public_ip'],
        '2014',
        timestamp('ymd-hns')
    )


if not (session := sc.session.get_data()):
    svr = SimpleRTMPServer()
    svr.create(host='0.0.0.0', port=2014)
    # svr.start()
    # svr.wait_closed(
    session.update({
        'server': svr,
        'public_ip': '47.102.108.149',
        'new_link': _make_link(),
    })
