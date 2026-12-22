<?php
declare(strict_types=1);

namespace DrakonExample;

function row(string $id, string $subject = 'Синтетический тендер'): array
{
    return ['sourceId'=>$id, 'subject'=>$subject, 'purchasePrice'=>500, 'currency'=>['code'=>'RUB']];
}

function task(array ...$rows): array
{
    return ['pages'=>[0=>['purchases'=>$rows,'next'=>null]]];
}

function sample(): array
{
    return [
        'filters'=>[1],
        'tasks'=>[1=>['poll'=>['pending','ready'],'pages'=>[
            0=>['purchases'=>[row('T-1')],'next'=>1],
            1=>['purchases'=>[row('T-2')],'next'=>null],
        ]]],
        'deals'=>['T-1'=>['id'=>7,'fields'=>['TITLE'=>'Старый заголовок','OPPORTUNITY'=>500]]],
        'seed_state'=>[1=>['last_success'=>['ok'=>true,'marker'=>'before']]],
    ];
}

function call_kinds(array $result): array { return array_column($result['calls'], 'kind'); }
function occurs(array $values, string $goal): int
{
    return count(array_filter($values, static fn ($v) => $v === $goal));
}

function expect(bool $condition, string $message): void
{
    if (!$condition) {
        throw new \RuntimeException('Expectation failed: ' . $message);
    }
}
