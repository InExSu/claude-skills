<?php
declare(strict_types=1);

namespace SeldonDrakon;

/** Offline vocabulary for the generated machines. This file never uses network or production config. */
final readonly class Request
{
    public function __construct(
        public bool $apply = false, public string $mode = 'update', public array $filters = [],
        public string $dateFrom = '', public string $dateTo = '', public int $limit = 0,
        public int $maxPages = 10, public int $maxPolls = 5
    ) {}
}

final class MemoryPort
{
    public array $state;
    public array $deals;
    public bool $reportEnabled;
    public array $calls = [];
    public array $trace = [];
    public array $journal = [];
    public array $writes = [];
    public int $lastId = 0;

    public function __construct(public readonly array $fixture)
    {
        foreach (['filters', 'tasks', 'deals', 'seed_state', 'receipts', 'reconcile', 'login'] as $key) {
            if (array_key_exists($key, $fixture) && !is_array($fixture[$key])) {
                throw new \InvalidArgumentException("$key: invalid fixture type");
            }
        }
        $this->state = $fixture['seed_state'] ?? [];
        $this->deals = $fixture['deals'] ?? [];
        $this->reportEnabled = !array_key_exists('report', $fixture) || $fixture['report'] !== null;
        foreach ($this->deals as $deal) {
            if (is_array($deal) && id_ok($deal['id'] ?? null)) {
                $this->lastId = max($this->lastId, $deal['id']);
            }
        }
    }

    public function task(int $filterId): mixed
    {
        return $this->fixture['tasks'][$filterId] ?? null;
    }

    public function call(string $kind, array $data = []): void
    {
        $this->calls[] = ['kind' => $kind] + $data;
    }
}

function id_ok(mixed $value): bool { return is_int($value) && $value > 0; }

function origin_ok(mixed $value): bool
{
    return is_string($value) && $value !== '' && trim($value) === $value;
}

function validate(Request $request): bool
{
    if (!in_array($request->mode, ['new', 'update'], true) || count($request->filters) > 200
        || count(array_filter($request->filters, id_ok(...))) !== count($request->filters)
        || $request->limit < 0 || $request->limit > 10000
        || $request->maxPages < 1 || $request->maxPages > 100
        || $request->maxPolls < 1 || $request->maxPolls > 100) {
        return false;
    }
    if ($request->dateFrom === '' && $request->dateTo === '') {
        return $request->mode === 'update';
    }
    $zone = new \DateTimeZone('UTC');
    $a = \DateTimeImmutable::createFromFormat('!Y-m-d', $request->dateFrom, $zone);
    $b = \DateTimeImmutable::createFromFormat('!Y-m-d', $request->dateTo, $zone);
    return $a && $b && $a->format('Y-m-d') === $request->dateFrom
        && $b->format('Y-m-d') === $request->dateTo && $a <= $b && $a->diff($b)->days <= 30;
}

function initialize(array &$ctx): void
{
    $ctx += ['valid' => validate($ctx['request']), 'locked' => false, 'run_error' => '',
        'fatal' => false, 'errors' => [], 'outcomes' => [], 'plans' => [], 'unknown' => [],
        'processed' => 0, 'filter_pos' => 0, 'filter_ids' => [], 'report' => 'not_requested',
        'mail' => 'not_requested', 'limited' => false, 'login_count' => 0];
}

function acquire(array &$ctx): void
{
    $p = $ctx['port'];
    $decision = $p->fixture['lock'] ?? 'acquired';
    $p->call('lock');
    $ctx['locked'] = $decision === 'acquired';
    $ctx['lock_reason'] = $decision === 'busy' ? 'busy' : 'lock_error';
}

function login(array &$ctx): void
{
    $p = $ctx['port'];
    $answers = $p->fixture['login'] ?? [200];
    $i = $ctx['login_count']++;
    $status = $answers[$i] ?? 401;
    $p->call('login', ['status' => $status]);
    $ctx['authenticated'] = $status === 200;
    $ctx['retry_login'] = $status === 401 && $i === 0;
}

function select_filters(array &$ctx): void
{
    $p = $ctx['port'];
    $raw = $ctx['request']->filters ?: ($p->fixture['filters'] ?? []);
    $p->call('select_filters');
    $ctx['selection_ok'] = $raw !== [] && array_is_list($raw) && count($raw) <= 200
        && count(array_filter($raw, id_ok(...))) === count($raw);
    if ($ctx['selection_ok']) {
        $ctx['filter_ids'] = array_values(array_unique($raw, SORT_REGULAR));
    }
}

function has_filter(array $ctx): bool { return $ctx['filter_pos'] < count($ctx['filter_ids']); }
function advance_filter(array &$ctx): void { $ctx['filter_pos']++; }

function limit_hit(array $ctx): bool
{
    $limit = $ctx['request']->limit;
    return $limit > 0 && $ctx['processed'] >= $limit;
}

function mark_remaining(array &$ctx): void { $ctx['limited'] = $ctx['limited'] || has_filter($ctx); }

function fail_run(array &$ctx, string $reason): void
{
    $ctx['run_error'] = $reason;
    $ctx['fatal'] = true;
}

function fail_filter(array &$ctx, bool $fatal): void
{
    if ($ctx['filter_error'] === '') {
        $ctx['filter_error'] = 'poll_budget_exhausted';
    }
    $ctx['errors'][] = $ctx['filter_id'] . ': ' . $ctx['filter_error'];
    if ($fatal) {
        fail_run($ctx, 'invalid_crm_map');
    }
}

function begin_filter(array &$ctx): void
{
    $id = $ctx['filter_ids'][$ctx['filter_pos']];
    $p = $ctx['port'];
    $task = $p->task($id);
    $request = $ctx['request'];
    $p->call('submit', ['filter_id' => $id, 'mode' => $request->mode,
        'date_from' => $request->dateFrom, 'date_to' => $request->dateTo]);
    $ctx = array_replace($ctx, ['filter_id' => $id, 'task' => $task, 'filter_error' => '',
        'ready' => false, 'polls' => 0, 'cursor' => 0, 'pages_read' => 0,
        'pages_complete' => false, 'rows' => [], 'plan' => [], 'record_index' => 0,
        'record_errors' => [], 'partial' => false]);
    if (!is_array($task) || ($task['submit_error'] ?? false) === true) {
        $ctx['filter_error'] = 'submit_failed';
    }
}

function poll(array &$ctx): void
{
    $states = $ctx['task']['poll'] ?? ['ready'];
    $ix = $ctx['polls']++;
    $status = is_array($states) ? ($states[$ix] ?? 'pending') : 'invalid';
    $ctx['port']->call('poll', ['filter_id' => $ctx['filter_id'], 'status' => $status]);
    $ctx['ready'] = $status === 'ready';
    if (!in_array($status, ['ready', 'pending'], true)) {
        $ctx['filter_error'] = 'task_failed';
    }
}

function can_poll(array $ctx): bool
{
    return $ctx['filter_error'] === '' && $ctx['polls'] < $ctx['request']->maxPolls;
}

function fetch_page(array &$ctx): void
{
    $pages = $ctx['task']['pages'] ?? [];
    $cursor = $ctx['cursor'];
    $page = is_array($pages) ? ($pages[$cursor] ?? null) : null;
    $ctx['port']->call('source_page', ['filter_id' => $ctx['filter_id'], 'cursor' => $cursor]);
    $ctx['pages_read']++;
    if (!is_array($page) || !is_array($page['purchases'] ?? null)
        || !array_is_list($page['purchases']) || !array_key_exists('next', $page)) {
        $ctx['filter_error'] = 'malformed_source_page';
        return;
    }
    foreach ($page['purchases'] as $row) {
        if (!is_array($row) || !origin_ok($row['seldonId'] ?? null)) {
            $ctx['filter_error'] = 'malformed_purchase';
            return;
        }
        $ctx['rows'][$row['seldonId']] ??= $row;
    }
    $next = $page['next'];
    if ($next === null) {
        $ctx['pages_complete'] = true;
    } elseif (!is_int($next) || $next <= $cursor) {
        $ctx['filter_error'] = 'invalid_source_cursor';
    } elseif ($ctx['pages_read'] >= $ctx['request']->maxPages) {
        $ctx['filter_error'] = 'source_page_budget_exhausted';
    } else {
        $ctx['cursor'] = $next;
    }
}

function read_map(array &$ctx): void
{
    $p = $ctx['port'];
    $needed = array_map('strval', array_keys($ctx['rows']));
    sort($needed, SORT_STRING);
    $p->call('crm_map', ['filter_id' => $ctx['filter_id'], 'origin_ids' => $needed]);
    $raw = $ctx['task']['crm_map'] ?? null;
    if (!array_key_exists('crm_map', $ctx['task'])) {
        $raw = ['complete' => true, 'rows' => []];
        foreach ($needed as $origin) {
            if (array_key_exists($origin, $p->deals)) {
                $deal = $p->deals[$origin];
                $raw['rows'][] = ['origin' => $origin, 'id' => is_array($deal) ? ($deal['id'] ?? null) : null];
            }
        }
    }
    if (!is_array($raw) || ($raw['complete'] ?? null) !== true || !is_array($raw['rows'] ?? null)
        || !array_is_list($raw['rows'])) {
        $ctx['filter_error'] = 'incomplete_crm_map';
        return;
    }
    $found = $owners = [];
    foreach ($raw['rows'] as $row) {
        if (!is_array($row) || !origin_ok($row['origin'] ?? null) || !id_ok($row['id'] ?? null)) {
            $ctx['filter_error'] = 'malformed_crm_map';
            return;
        }
        $origin = $row['origin'];
        $id = $row['id'];
        if (!isset($ctx['rows'][$origin]) || ($found[$origin] ?? $id) !== $id
            || ($owners[$id] ?? $origin) !== $origin) {
            $ctx['filter_error'] = 'ambiguous_crm_map';
            return;
        }
        $found[$origin] = $id;
        $owners[$id] = $origin;
    }
    $ctx['map'] = $found;
}

function field_text(mixed $value): string
{
    return is_string($value) || is_int($value) ? trim((string)$value) : '';
}

/** Portable subset; TITLE is independent of the subject field. */
function map_fields(array $row, bool $existing): array
{
    $fields = [];
    $subject = field_text($row['subject'] ?? null);
    $number = field_text($row['notificationNumber'] ?? null);
    $organizer = is_array($row['organizer'] ?? null) ? $row['organizer'] : [];
    $name = field_text($organizer['name'] ?? null);
    $inn = field_text($organizer['inn'] ?? null);
    if (!$existing || ($number !== '' && $name !== '' && $inn !== '')) {
        $fields['TITLE'] = sprintf('Тендер %s | %s ( ИНН:%s)', $number ?: $row['seldonId'], $name, $inn);
    }
    if ($subject !== '') {
        $fields['UF_CRM_PROCUREMET_NAME_FN'] = $subject;
    }
    $amount = $row['purchasePrice'] ?? null;
    $currency = $row['currency'] ?? null;
    if (is_array($currency)) {
        $currency = $currency['code'] ?? null;
    }
    if ((is_int($amount) || (is_float($amount) && is_finite($amount))) && $amount >= 0
        && is_string($currency) && preg_match('/^[a-zA-Z]{3}$/D', $currency)) {
        $fields['OPPORTUNITY'] = $amount;
        $fields['CURRENCY_ID'] = strtoupper($currency);
    }
    if ($inn !== '') {
        $fields['UF_CRM_CUSTOMER_INN_FN'] = $inn;
    }
    $link = field_text($row['purchaseLink'] ?? null);
    if ($link !== '') {
        $fields['UF_CRM_PROCUREMET_LINK_FN'] = $link;
    }
    if (!$existing) {
        $fields['ORIGIN_ID'] = $row['seldonId'];
        $fields['ORIGINATOR_ID'] = 'seldon';
    }
    return $fields;
}

function build_plan(array &$ctx): void
{
    $result = [];
    foreach ($ctx['rows'] as $row) {
        $origin = $row['seldonId'];
        $id = $ctx['map'][$origin] ?? null;
        $fields = map_fields($row, $id !== null);
        $action = $id === null ? 'create' : ($fields === [] ? 'skip' : 'update');
        $result[] = ['origin' => $origin, 'id' => $id, 'action' => $action, 'fields' => $fields];
    }
    if ($ctx['request']->limit > 0) {
        $take = max(0, $ctx['request']->limit - $ctx['processed']);
        $ctx['partial'] = $take < count($result);
        $result = array_slice($result, 0, $take);
    }
    $ctx['limited'] = $ctx['limited'] || $ctx['partial'];
    $ctx['plan'] = $result;
    $ctx['plans'][$ctx['filter_id']] = $result;
}

function preview(array &$ctx): void { $ctx['processed'] += count($ctx['plan']); }

function next_record(array &$ctx): bool
{
    while ($ctx['record_index'] < count($ctx['plan'])) {
        $ctx['record'] = $ctx['plan'][$ctx['record_index']++];
        $ctx['processed']++;
        if ($ctx['record']['action'] !== 'skip') {
            return true;
        }
    }
    return false;
}

function write_allowed(array $ctx): bool
{
    $r = $ctx['record'];
    return $r['action'] !== 'create' || !isset($ctx['unknown'][$r['origin']]);
}

function record_error(array &$ctx, string $reason): void
{
    $ctx['record_errors'][] = ['origin' => $ctx['record']['origin'], 'reason' => $reason];
}

function defer_record(array &$ctx): void { record_error($ctx, 'unconfirmed_create_blocked'); }

function save_pending(array &$ctx): void
{
    $p = $ctx['port'];
    $r = $ctx['record'];
    $p->call('journal_pending', ['origin' => $r['origin']]);
    $ctx['pending_ok'] = ($p->fixture['journal_pending'] ?? true) === true;
    if (!$ctx['pending_ok']) {
        record_error($ctx, 'journal_pending_failed');
        return;
    }
    $p->journal[] = $r + ['status' => 'pending', 'old' => $p->deals[$r['origin']] ?? null];
}

function write_deal(array &$ctx): void
{
    $p = $ctx['port'];
    $r = $ctx['record'];
    $origin = $r['origin'];
    $create = $r['action'] === 'create';
    $p->call('crm_write', ['action' => $r['action'], 'origin' => $origin]);
    $p->writes[] = $r;
    $receipts = $p->fixture['receipts'] ?? [];
    $raw = array_key_exists($origin, $receipts) ? $receipts[$origin]
        : ['http' => 200, 'result' => $create ? ++$p->lastId : true];
    $ctx['receipt'] = 'unknown';
    $ctx['receipt_id'] = null;
    if (is_array($raw) && is_int($raw['http'] ?? null) && $raw['http'] >= 200 && $raw['http'] < 300) {
        $answer = $raw['result'] ?? null;
        if ($create ? id_ok($answer) : $answer === true) {
            $ctx['receipt'] = 'applied';
            $ctx['receipt_id'] = $create ? $answer : $r['id'];
        } elseif ($answer === false) {
            $ctx['receipt'] = 'failed';
        }
    }
}

function reconcile(array &$ctx): void
{
    $p = $ctx['port'];
    $origin = $ctx['record']['origin'];
    $p->call('crm_reconcile', ['origin' => $origin]);
    $id = $p->fixture['reconcile'][$origin] ?? null;
    if (id_ok($id)) {
        $ctx['receipt'] = 'applied';
        $ctx['receipt_id'] = $id;
    } else {
        $ctx['unknown'][$origin] = true;
    }
}

function save_receipt(array &$ctx): void
{
    $p = $ctx['port'];
    $r = $ctx['record'];
    $origin = $r['origin'];
    $status = $ctx['receipt'];
    if ($status === 'applied') {
        $id = $ctx['receipt_id'];
        $p->lastId = max($p->lastId, $id);
        $old = $p->deals[$origin]['fields'] ?? [];
        $p->deals[$origin] = ['id' => $id, 'fields' => array_replace(is_array($old) ? $old : [], $r['fields'])];
    } else {
        record_error($ctx, 'write_' . $status);
    }
    $p->call('journal_receipt', ['origin' => $origin, 'status' => $status]);
    if (($p->fixture['journal_receipt'] ?? true) === true) {
        $p->journal[] = $r + ['status' => $status, 'receipt_id' => $ctx['receipt_id']];
    } else {
        record_error($ctx, 'journal_receipt_failed');
    }
}

function settle_filter(array &$ctx): void
{
    $p = $ctx['port'];
    $key = $ctx['filter_id'];
    $ok = $ctx['filter_error'] === '' && $ctx['record_errors'] === [] && !$ctx['partial'];
    $a = ['ok' => $ok, 'partial' => $ctx['partial'], 'reason' => $ctx['filter_error'],
        'record_errors' => $ctx['record_errors']];
    $ctx['outcomes'][$key] = $a;
    if ($ctx['record_errors'] !== []) {
        $ctx['errors'][] = "$key: record_errors";
    }
    if ($ctx['request']->apply) {
        $p->call('state_attempt', ['filter_id' => $key]);
        if (($p->fixture['state_write'] ?? true) !== true) {
            $ctx['errors'][] = "$key: state_write_failed";
            return;
        }
        $p->state[$key] = ['last_attempt' => $a,
            'last_success' => $ok ? $a : ($p->state[$key]['last_success'] ?? null)];
    }
}

function import_status(array $ctx): string
{
    return $ctx['fatal'] ? 'fatal' : ($ctx['errors'] !== [] ? 'failed' : ($ctx['limited'] ? 'partial' : 'complete'));
}

function publish_report(array &$ctx): void
{
    $p = $ctx['port'];
    $p->call('report', ['status' => import_status($ctx), 'processed' => $ctx['processed']]);
    $ctx['report'] = ($p->fixture['report'] ?? true) === true ? 'published' : 'failed';
}

function should_notify(array $ctx): bool
{
    return ($ctx['fatal'] || $ctx['errors'] !== []) && !($ctx['port']->fixture['interactive'] ?? false);
}

function notify(array &$ctx): void
{
    $p = $ctx['port'];
    $p->call('mail');
    $ctx['mail'] = ($p->fixture['mail'] ?? true) === true ? 'sent' : 'failed';
}

function finish(array &$ctx): void
{
    $p = $ctx['port'];
    if ($ctx['locked']) {
        $p->call('unlock');
        $ctx['locked'] = false;
    }
    $code = $ctx['fatal'] ? 1 : ($ctx['errors'] !== [] ? 2 : ($ctx['report'] === 'failed' ? 3 : 0));
    $unknown = array_map('strval', array_keys($ctx['unknown']));
    sort($unknown, SORT_STRING);
    $ctx['result'] = ['status' => import_status($ctx), 'exit_code' => $code,
        'mode' => $ctx['request']->mode, 'reason' => $ctx['run_error'], 'errors' => $ctx['errors'],
        'plans' => $ctx['plans'], 'filters' => $ctx['outcomes'], 'processed' => $ctx['processed'],
        'report' => $ctx['report'], 'mail' => $ctx['mail'], 'state' => $p->state, 'deals' => $p->deals,
        'journal' => $p->journal, 'writes' => $p->writes, 'calls' => $p->calls,
        'trace' => $p->trace, 'unknown_origins' => $unknown];
}
