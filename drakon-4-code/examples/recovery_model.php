<?php
declare(strict_types=1);

// Independent bounded teaching model. No PHP importer, disk or provider is called.
function explore(bool $repeatOnEmpty): array
{
    $queue = [['start', 0, []]];
    $seen = [];
    for ($i = 0; $i < count($queue); $i++) {
        [$phase, $creates, $trace] = $queue[$i];
        if ($creates > 1) {
            return [$trace, count($seen)];
        }
        $key = "$phase:$creates";
        if (isset($seen[$key])) {
            continue;
        }
        $seen[$key] = true;
        // Every path covers at most one submission and one restart, unless the mutant repeats.
        $moves = match ($phase) {
            'start' => [['pending', 0, 'persist intent']],
            'pending' => [
                ['done', 1, 'create accepted and receipt persisted'],
                ['lost', 1, 'create accepted, receipt lost'],
                ['lost', 0, 'create not accepted, receipt lost'],
            ],
            'lost' => [['restarted', 0, 'restart without receipt']],
            'restarted' => [
                ...($creates === 1 ? [['done', 0, 'unique deal found, confirm']] : []),
                ['empty', 0, 'empty lookup (may be stale)'],
            ],
            'empty' => $repeatOnEmpty
                ? [['done', 1, 'retry create after empty lookup']]
                : [['quarantine', 0, 'quarantine without writing']],
            default => [],
        };
        foreach ($moves as [$next, $delta, $event]) {
            $queue[] = [$next, $creates + $delta, [...$trace, $event]];
        }
    }
    return [null, count($seen)];
}

$args = array_slice($argv, 1);
if ($args !== [] && $args !== ['--mutant']) {
    fwrite(STDERR, "Usage: php recovery_model.php [--mutant]\n");
    exit(2);
}
[$counterexample, $states] = explore($args === ['--mutant']);
if ($counterexample !== null) {
    echo 'FAIL: duplicate create: ' . implode(' → ', $counterexample) . "\n";
    exit(1);
}
echo "PASS: no duplicate create in $states reachable model states\n";
