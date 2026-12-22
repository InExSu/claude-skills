<?php
declare(strict_types=1);

namespace DrakonExample;

if (!is_file(__DIR__ . '/generated/engine.php')) {
    fwrite(STDERR, "Run php generate.php first (no generated engine in a clean checkout).\n");
    exit(1);
}
require_once __DIR__ . '/generated/engine.php';
require_once __DIR__ . '/fixtures.php';

function parse_cli(array $args): array
{
    $flags = ['apply', 'dry-run', 'help'];
    $values = ['mode', 'date-from', 'date-to', 'filter-id', 'limit', 'max-pages', 'max-polls', 'fixture'];
    $out = [];
    while ($args !== []) {
        $item = array_shift($args);
        if (!preg_match('/^--([a-z-]+)(?:=(.*))?$/sD', $item, $m)) {
            throw new \InvalidArgumentException("Unsupported option: $item");
        }
        $key = $m[1];
        if (isset($out[$key])) {
            throw new \InvalidArgumentException("Duplicate option: --$key");
        }
        if (in_array($key, $flags, true) && !isset($m[2])) {
            $out[$key] = true;
            continue;
        }
        if (!in_array($key, $values, true)) {
            throw new \InvalidArgumentException("Unknown option or unexpected value: --$key");
        }
        $text = $m[2] ?? array_shift($args);
        if ($text === null || $text === '' || str_starts_with($text, '--')) {
            throw new \InvalidArgumentException("Missing value: --$key");
        }
        $out[$key] = $text;
    }
    if (isset($out['apply'], $out['dry-run'])) {
        throw new \InvalidArgumentException('--apply and --dry-run are mutually exclusive');
    }
    return $out;
}

function cli_int(string $value): int
{
    if (!preg_match('/^[0-9]{1,18}$/D', $value) || strlen($value) > strlen((string)PHP_INT_MAX)
        || (strlen($value) === strlen((string)PHP_INT_MAX) && strcmp($value, (string)PHP_INT_MAX) > 0)) {
        throw new \InvalidArgumentException('Expected a nonnegative integer');
    }
    return (int)$value;
}

function read_local_fixture(string $path): array
{
    if (str_contains($path, '://')) {
        throw new \InvalidArgumentException('Use a local JSON file; URL is forbidden');
    }
    $path = realpath($path);
    if ($path === false || !is_file($path) || strtolower(pathinfo($path, PATHINFO_EXTENSION)) !== 'json'
        || filesize($path) > 1_048_576) {
        throw new \InvalidArgumentException('Expected a local JSON fixture of at most 1 MiB');
    }
    $raw = file_get_contents($path, false, null, 0, 1_048_577);
    if ($raw === false || strlen($raw) > 1_048_576 || !str_starts_with(ltrim($raw), '{')) {
        throw new \InvalidArgumentException('Expected a JSON object fixture');
    }
    return json_decode($raw, true, 512, JSON_THROW_ON_ERROR);
}

function main_cli(array $args): int
{
    try {
        $o = parse_cli($args);
        if (isset($o['help'])) {
            echo "Offline source → CRM simulation; --apply affects only the fixture in memory.\n"
                . "Usage: php cli.php [--dry-run|--apply] [--mode new|update] [--filter-id 1,2]\n"
                . "   [--date-from YYYY-MM-DD --date-to YYYY-MM-DD] [--limit N]\n"
                . "   [--max-pages N] [--max-polls N] [--fixture path.json]\n";
            return 0;
        }
        $mode = $o['mode'] ?? 'update';
        if (!in_array($mode, ['update', 'new'], true)) {
            throw new \InvalidArgumentException('Expected --mode new or update');
        }
        $filters = isset($o['filter-id']) ? array_map(cli_int(...), explode(',', $o['filter-id'])) : [];
        $request = new Request(isset($o['apply']), $mode, $filters, $o['date-from'] ?? '', $o['date-to'] ?? '',
            cli_int($o['limit'] ?? '0'), cli_int($o['max-pages'] ?? '10'), cli_int($o['max-polls'] ?? '5'));
        $fixture = isset($o['fixture']) ? read_local_fixture($o['fixture']) : sample();
        $out = execute($request, $fixture);
        echo json_encode($out, JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE) . "\n";
        return $out['exit_code'];
    } catch (\Throwable $error) {
        fwrite(STDERR, "Invalid offline request: {$error->getMessage()}\n");
        return 1;
    }
}

if (realpath($_SERVER['SCRIPT_FILENAME'] ?? '') === __FILE__) {
    exit(main_cli(array_slice($argv, 1)));
}
