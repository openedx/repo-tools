import subprocess
from pathlib import Path

import click

SCRIPT = Path(__file__).parent / 'script_to_replace_static.sh'


@click.command()
@click.option('--path', help='use syntax: --path {path_to_input_file/directory}')
def main(path):
    """
    Function to handle input path for refactoring.
    HOW_TO_USE: when running as a repo tool, use following syntax to run the command:
        replace_staticfiles --path {path_to_input_file/directory}
    """
    subprocess.run([str(SCRIPT), path])


if __name__ == '__main__':
    main()

