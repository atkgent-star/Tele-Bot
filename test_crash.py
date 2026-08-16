import sys
import traceback
try:
    from src.scripts.ml_inference_runner import main
    main()
except BaseException as e:
    print('CRASH CAUGHT:')
    traceback.print_exc(file=sys.stdout)
