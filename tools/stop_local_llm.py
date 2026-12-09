"""Stop any active local LLM worker subprocess and verify clean process/memory release."""

import subprocess
import sys


def main() -> int:
    subprocess.run(['pkill', '-TERM', '-f', 'teaching_alpha/local_llm_worker.py'], check=False)
    check = subprocess.run(['pgrep', '-fl', 'local_llm_worker.py'], capture_output=True, text=True, check=False)
    if check.stdout.strip():
        subprocess.run(['pkill', '-KILL', '-f', 'teaching_alpha/local_llm_worker.py'], check=False)
        check = subprocess.run(['pgrep', '-fl', 'local_llm_worker.py'], capture_output=True, text=True, check=False)
    if check.stdout.strip():
        print('Active worker processes remain:', check.stdout.strip(), file=sys.stderr)
        return 1
    print('Cleanup verified: 0 active local_llm_worker.py processes.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
