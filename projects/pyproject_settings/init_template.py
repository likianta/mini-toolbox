import lk_logger
import os
import re
from argsense import cli
from lk_utils import dedent
from lk_utils import fs

lk_logger.setup(quiet=True, show_varnames=True)

uv_template = dedent(
    """
    [project]
    name = "<package_name>"
    version = "0.1.0"
    description = ""
    authors = [{ name = "Likianta", email = "likianta@foxmail.com" }]
    # license = "MIT"
    # readme = "README.md"
    requires-python = ">=<pyversion>"
    dependencies = []

    [dependency-groups]
    dev = []
    
    [build-system]
    requires = ["hatchling"]
    build-backend = "hatchling.build"

    # [project.optional-dependencies]
    # ...

    # [project.scripts]
    # ...

    # [project.urls]
    # homepage = "https://github.com/likianta/<package_name>"

    [tool.hatch.build.targets.wheel]
    packages = ["<package_name_snakecase>"]
    
    [tool.ruff]
    line-length = 80

    [tool.ruff.format]
    quote-style = "single"

    [tool.ruff.lint.isort]
    force-single-line = true
    no-sections = true

    [tool.ruff.per-file-ignores]
    "__init__.py" = ["F401", "F403"]

    # [tool.ty.rules]
    # invalid-type-form = "ignore"
    # unresolved-attribute = "ignore"

    [[tool.uv.index]]
    name = "tsinghua"
    url = "https://pypi.tuna.tsinghua.edu.cn/simple/"
    default = true

    [[tool.uv.index]]
    name = "likianta"
    url = "http://localhost:2191/"
    explicit = true

    [tool.uv.sources]
    # ...
    """
)
poetry_template = dedent(
    """
    [project]
    name = "<package_name>"
    version = "0.1.0"
    description = ""
    # readme = "README.md"
    authors = [{ name = "Likianta", email = "likianta@foxmail.com" }]
    packages = [{ include = "<package_name_snakecase>" }]
    requires-python = ">=<pyversion>"
    dynamic = ["dependencies"]
    # license = "MIT"
    
    # [project.urls]
    # homepage = "https://github.com/likianta/<package_name>"
    
    [tool.poetry.dependencies]
    python = "^<pyversion>"
    
    [[tool.poetry.source]]
    name = "<primary_source_name>"
    url = "<primary_source_url>"
    priority = "primary"
    
    [[tool.poetry.source]]
    name = "<secondary_source_name>"
    url = "<secondary_source_url>"
    priority = "supplemental"

    [tool.ruff]
    line-length = 80

    [tool.ruff.format]
    quote-style = "single"

    [tool.ruff.lint.isort]
    force-single-line = true
    no-sections = true

    [tool.ruff.per-file-ignores]
    "__init__.py" = ["F401", "F403"]
    
    [build-system]
    requires = ["poetry-core"]
    build-backend = "poetry.core.masonry.api"
    """
)


@cli
def main(
    target_dir: str,
    package_name: str = '',
    pyversion: str = '3.12',
    pyproject_type: str = 'uv',
    primary_source: str = 'tsinghua',
    secondary_source: str = 'localhost',
) -> None:
    """
    params:
        pyversion (-v):
        pyproject_type (-t): 'uv' or 'poetry'
        primary_source (-p): 'aliyun' or 'tsinghua'
        secondary_source (-s):
            value           url
            --------------  ---------------------------
            localhost       http://localhost:2191/
            47.102.108.149  http://47.102.108.149:2191/
            likianta.top    http://likianta.top:2191/
    """
    if not target_dir:
        target_dir = os.getcwd()
    if not package_name:
        package_name = (
            fs.dirname(target_dir).lower().replace('_', '-').replace(' ', '-')
        )
    assert re.match(r'[-a-z]+', package_name)
    print(package_name, ':v2')

    output = (
        (uv_template if pyproject_type == 'uv' else poetry_template)
        .replace('<package_name>', package_name)
        .replace('<package_name_snakecase>', package_name.replace('-', '_'))
        .replace('<pyversion>', pyversion)
        .replace('<primary_source_name>', primary_source)
        .replace(
            '<primary_source_url>',
            {
                'aliyun': 'https://mirrors.aliyun.com/pypi/simple/',
                'tsinghua': 'https://pypi.tuna.tsinghua.edu.cn/simple/',
            }[primary_source],
        )
        .replace('<secondary_source_name>', 'likianta')
        .replace(
            '<secondary_source_url>',
            {
                'localhost': 'http://localhost:2191/',
                '47.102.108.149': 'http://47.102.108.149:2191/',
                'likianta.top': 'http://likianta.top:2191/',
            }[secondary_source],
        )
    )
    fs.dump(output, target_dir + '/pyproject.toml', 'plain')


if __name__ == '__main__':
    # pox projects/pyproject_settings/init_template.py <dir>
    # pox projects/pyproject_settings/init_template.py <dir> -v 3.8
    cli.run(main)
