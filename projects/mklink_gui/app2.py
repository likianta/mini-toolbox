"""
UI is created with Streamlit Canary V3.
"""

import os
import streamlit_canary as sc
from streamlit_canary import components_v3 as v3
from lk_utils import dedent
from lk_utils import fs
from neoprint import print


def main() -> None:
    v3.Title('Make Symlink')

    with v3.PathInput('Source path', candidates=[]) as src_inp:
        pass

    with v3.PathInput('Target path', candidates=[]) as tgt_inp:
        pass

    path_i = sc.Property('')
    path_o = sc.Property('')
    path_i.bind(src_inp.value)
    path_o.bind((src_inp.value, tgt_inp.value), lambda x: _resolve_path_o(*x))

    # preview
    with v3.Info(
        sc.bind(
            (path_i, path_o),
            lambda x: dedent(
                """
                **Preview**

                :maple_leaf: :red[{}]

                :four_leaf_clover: :green[{}]
                """.format(*x)
            ),
        ),
        visible=sc.bind((path_i, path_o), lambda x: all(x)),
    ):
        pass

    linkable = sc.Property(False)
    linkable.bind((path_i, path_o), lambda x: _check_linkable(*x))
    with v3.Button(
        'Make link',
        # type='primary',
        type=sc.bind(linkable, lambda x: 'primary' if x else 'secondary'),
        width='stretch',
        enabled=sc.bind(linkable),
    ) as btn:

        @btn.on_click
        def _():
            print('symlink: {} -> {}'.format(path_i.get(), path_o.get()), ':r2')
            fs.make_link(path_i.get(), path_o.get(), True)
            path_o.on_change.emit()


def _check_linkable(path_i: str, path_o: str) -> bool:
    if path_i and path_o:
        if fs.exist(path_o):
            if fs.basename(path_o) == fs.basename(path_i):
                return False
            elif fs.normpath(os.path.realpath(path_o)) == path_i:
                return False
            else:
                return True
        else:
            return True
    else:
        return False


def _resolve_path_o(path_i: str, path_o: str) -> str:
    if path_o:
        if fs.exist(path_o):
            if path_i:
                if fs.basename(path_o) == fs.basename(path_i):
                    return ''
                # elif fs.normpath(os.path.realpath(path_o)) == path_i:
                #     return ''
                else:
                    return '{}/{}'.format(path_o, fs.basename(path_i))
            else:
                return ''
        else:
            return path_o
    else:
        return ''


if __name__ == '__main__':
    # python projects.mklink_gui.app2
    sc.run(main, port=2009)
