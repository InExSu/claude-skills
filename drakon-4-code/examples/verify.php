<?php
declare(strict_types=1);

namespace DrakonExample;

require_once __DIR__ . '/fixtures.php';

function run_local(string $root, array $args): array
{
    $process = proc_open([PHP_BINARY, '-n', ...$args],
        [['pipe','r'],['pipe','w'],['pipe','w']], $pipes, $root);
    if (!is_resource($process)) {
        throw new \RuntimeException('Cannot start isolated PHP CLI');
    }
    fclose($pipes[0]);
    $out = stream_get_contents($pipes[1]);
    $err = stream_get_contents($pipes[2]);
    fclose($pipes[1]);
    fclose($pipes[2]);
    return [proc_close($process), $out, $err];
}

function copy_fixture_project(string $source, string $dest): void
{
    foreach (['', '/generated', '/schemes'] as $dir) {
        if ($dir !== '' && !mkdir($dest . $dir, 0700)) {
            throw new \RuntimeException('Failed to create temporary directory');
        }
    }
    foreach (['generate.php','support.php','fixtures.php','generated/engine.php',
              'generated/test_engine.php','schemes/run.drakon','schemes/filter.drakon',
              'schemes/acceptance.drakon'] as $name) {
        if (!copy("$source/$name", "$dest/$name")) {
            throw new \RuntimeException('Failed to copy isolated source');
        }
    }
}

function remove_fixture_project(string $root): void
{
    $it = new \RecursiveIteratorIterator(new \RecursiveDirectoryIterator($root, \FilesystemIterator::SKIP_DOTS),
        \RecursiveIteratorIterator::CHILD_FIRST);
    foreach ($it as $p) {
        $p->isDir() ? rmdir($p->getPathname()) : unlink($p->getPathname());
    }
    rmdir($root);
}

function verify(string $root): void
{
    foreach ([['generate.php','--check'], ['generated/test_engine.php']] as $args) {
        [$rc,$out,$err] = run_local($root, $args);
        expect($rc === 0, $out . $err);
        echo $out;
    }
    foreach ([
        [[],0,'complete',0], [['--apply'],0,'complete',2],
        [['--apply','--limit','1'],0,'partial',1], [['--apply','--mode','new'],1,'fatal',0],
    ] as [$args,$expectedRc,$status,$writes]) {
        [$rc,$out,$err] = run_local($root, ['cli.php',...$args]);
        expect($rc === $expectedRc, $out . $err);
        $v = json_decode($out, true, 512, JSON_THROW_ON_ERROR);
        expect($v['status'] === $status && count($v['writes']) === $writes, 'CLI mismatch');
        echo 'PASS CLI ' . ($args === [] ? '(default dry-run)' : implode(' ', $args)) . "\n";
    }
    [$rc,, $err] = run_local($root, ['cli.php','--apply','--fixture=https://invalid.example/demo.json']);
    expect($rc === 1 && str_contains($err, 'URL is forbidden'), 'CLI must reject external fixture');
    echo "PASS CLI rejects non-file fixture\n";

    $temp = sys_get_temp_dir() . '/drakon-verify-' . bin2hex(random_bytes(12));
    if (!mkdir($temp, 0700)) {
        throw new \RuntimeException('Failed to create mutation workspace');
    }
    try {
        copy_fixture_project($root, $temp);
        $path = "$temp/schemes/filter.drakon";
        $d = json_decode(file_get_contents($path), true, 512, JSON_THROW_ON_ERROR);
        $guard = null;
        foreach ($d['items'] as $n) {
            if ($n['type'] === 'branch' && str_starts_with($n['content'], 'plan | ')) {
                $guard = $d['items'][$n['one']]['one'];
                break;
            }
        }
        expect($guard !== null && $d['items'][$guard]['type'] === 'question'
            && $d['items'][$guard]['content'] === '$ctx[\'request\']->apply', 'cannot locate plan mode guard');
        $d['items'][$guard]['flag1'] = 1 - $d['items'][$guard]['flag1'];
        file_put_contents($path, json_encode($d, JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE));
        [$rc,,$err] = run_local($temp, ['generate.php','--check']);
        expect($rc === 1 && str_contains($err, 'Generated drift:'), 'mutation did not trigger drift');
        [$rc,$out,$err] = run_local($temp, ['generate.php']);
        expect($rc === 0, $out . $err);
        [$rc,,$err] = run_local($temp, ['generated/test_engine.php','test_dry']);
        expect($rc === 1 && str_contains($err, 'Expectation failed: dry-run zero writes'),
            'unsafe edge must fail the unchanged acceptance test');
        echo "PASS drift detection and negative dry-run mutation\n";
        copy("$root/schemes/filter.drakon", $path);
        $support = "$temp/support.php";
        $old = file_get_contents($support);
        $mutant = str_replace("|| (\$number !== '' && \$name !== '' && \$inn !== '')",
            "|| \$subject !== '' || (\$number !== '' && \$name !== '' && \$inn !== '')", $old, $count);
        expect($count === 1, 'cannot locate complete title guard');
        file_put_contents($support, $mutant);
        [$rc,$out,$err] = run_local($temp, ['generate.php']);
        expect($rc === 0, $out . $err);
        [$rc,,$err] = run_local($temp, ['generated/test_engine.php','test_subject_parity']);
        expect($rc === 1 && str_contains($err, 'Expectation failed: partial subject updates only SUBJECT'),
            'reintroduced subject-based TITLE must fail the unchanged acceptance test');
        echo "PASS negative partial-subject mutation\n";
    } finally {
        remove_fixture_project($temp);
    }
}

try {
    verify(__DIR__);
} catch (\Throwable $error) {
    fwrite(STDERR, $error->getMessage() . "\n");
    exit(1);
}
