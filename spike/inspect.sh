#!/bin/sh
docker exec gavelspike-flagsmith-1 sh -c '
grep -rn "compute_experiment_results\|compute_experiment_exposures" . 2>/dev/null | grep "\.py:" | grep -v "/tests/"
echo --- recurring
grep -rln "register_recurring_task" . 2>/dev/null | grep "\.py$" | grep -v "/tests/" | xargs grep -ln "xperiment" 2>/dev/null
echo --- transitions
grep -rn -A8 "VALID_STATUS_TRANSITIONS =" experimentation/
'
