<?php

/**
 * Test helpers for the edit_subject plugin.
 *
 * NEVER install this on a real server. It is mounted into the Roundcube
 * container of the test environment only and lets the tests simulate
 * storage failures that a healthy IMAP server does not produce on demand.
 *
 * Without the environment variable EDIT_SUBJECT_TESTKIT=1 (set by the
 * compose file of the tests) nothing in here does anything: the plugin
 * registers nothing, and the storage driver reads no control file and
 * behaves like rcube_imap.
 *
 * Control: the runner writes /var/roundcube/testctl/<user>.json with
 *   refuse_delete_uids  delete_message() returns false and does nothing
 *   noop_expunge_uids   expunge_message() returns true and does nothing
 *                       (what Dovecot answers without the "e" right)
 *   abort_hook_uids     the message_delete hook (Roundcube 1.7) aborts
 *   corrupt_append      one byte is appended to the file before APPEND
 *   lose_append_answer  the message is stored, but save_message() returns
 *                       false as after a lost connection
 *   disable_uidplus     UIDPLUS is taken from the capabilities of the
 *                       connection (imap_disabled_caps) from now on; the
 *                       session keeps what it has cached
 *   vanish_before_unflag_uids  right before \Deleted is taken from one of
 *                       these messages it is expunged, as the EXPUNGE of
 *                       another client would do it while it is flagged
 *   noop_in_saved_hook  a message_saved hook sends NOOP, so the answer of
 *                       the APPEND is no longer the last one Roundcube has
 *   expunge_after_append_uids  right after the APPEND these messages are
 *                       flagged \Deleted and expunged, as another client
 *                       deleting them would do it (the APPEND answer stays)
 *   move_after_append_uids  right after the APPEND these messages are moved
 *                       to the folder move_to (default "Archiv")
 *   wait_at_gate        name of a gate: right after the APPEND the request
 *                       stays in the message_saved hook until the file
 *                       <name>.open exists (at most 120 s). While it waits,
 *                       <user>.waiting.<name> exists. The load tests use this
 *                       to have many requests in the middle of the procedure
 *                       at the same moment.
 *   expunge_before_fetch  {"uid": n, "items": "(UID)", "nth": k}: right before
 *                       the k-th UID FETCH of exactly these items for message
 *                       n, that message is flagged \Deleted and expunged over
 *                       a second connection. The connection of the plugin
 *                       still shows it to this command and learns of the
 *                       removal in the same answer. The items "BODY[1]" mean
 *                       the request for that part of the message.
 *   expunge_others_before_fetch  list of UID sets like "3,25": right before
 *                       every FETCH of a request to Roundcube the next set is
 *                       flagged \Deleted and expunged the same way, as in a
 *                       folder many users work in
 *   exhaust_memory_in_saved_hook  a message_saved hook takes all the memory
 *                       there is: PHP ends the request with a fatal error
 *                       between the APPEND and the check of the copy
 * Observation: every APPEND from a file and every removal by
 * expunge_before_fetch and expunge_others_before_fetch (with the answer the
 * plugin got) is recorded in
 *   /var/roundcube/testctl/<user>.observed.json
 * and every request of the plugin with its start and end in
 *   /var/roundcube/testctl/<user>.timeline.jsonl (one JSON object per line)
 */
class edit_subject_testkit extends rcube_plugin
{
    public function init()
    {
        if (getenv('EDIT_SUBJECT_TESTKIT') !== '1') {
            return;
        }

        $rcmail = rcmail::get_instance();

        // the storage object reads this when it connects, later in the request
        if (edit_subject_testkit_ctl::get('disable_uidplus', false)) {
            $rcmail->config->set('imap_disabled_caps', ['UIDPLUS']);
        }

        // Roundcube 1.4 names the server in default_host and default_port
        $imap_host = $rcmail->config->get('imap_host');

        if ($imap_host === null) {
            $imap_host = $rcmail->config->get('default_host') . ':' . $rcmail->config->get('default_port');
        }

        // Lets the tests bind their results to the versions actually running.
        if (!headers_sent()) {
            header('X-Edit-Subject-Testkit: rc=' . RCMAIL_VERSION
                . '; php=' . PHP_VERSION
                . '; messages_cache=' . ($rcmail->config->get('messages_cache') ? 1 : 0)
                . '; storage=' . $rcmail->config->get('storage_driver', 'imap')
                . '; db=' . preg_replace('/:.*$/s', '', (string) $rcmail->config->get('db_dsnw'))
                . '; imap_host=' . implode(',', (array) $imap_host)
                . '; keep_original=' . ($rcmail->config->get('edit_subject_keep_original') ? 1 : 0)
                . '; disabled_caps=' . implode(',', (array) $rcmail->config->get('imap_disabled_caps'))
                . '; force_caps=' . ($rcmail->config->get('imap_force_caps') ? 1 : 0)
                . '; imap_debug=' . ($rcmail->config->get('imap_debug') ? 1 : 0)
                . '; secure_urls=' . ($rcmail->config->get('use_secure_urls') ? 1 : 0)
                . '; max_message_size=' . $rcmail->config->get('edit_subject_max_message_size')
                . '; memory_limit=' . ini_get('memory_limit'));
        }

        $this->add_hook('message_delete', [$this, 'message_delete']);
        $this->add_hook('message_saved', [$this, 'message_saved']);

        // record the memory peak of every edit request (test case 14)
        if ($rcmail->action == 'plugin.edit_subject') {
            register_shutdown_function(function () {
                edit_subject_testkit_ctl::observe([
                    'memory_peak' => memory_get_peak_usage(true),
                    'memory_limit' => ini_get('memory_limit'),
                ]);
            });
        }

        // when every request of the plugin started and ended (load tests)
        if (strpos((string) $rcmail->action, 'plugin.edit_subject') === 0) {
            $action = (string) $rcmail->action;
            $started = (float) ($_SERVER['REQUEST_TIME_FLOAT'] ?? microtime(true));
            register_shutdown_function(function () use ($action, $started) {
                edit_subject_testkit_ctl::timeline([
                    'event' => 'request',
                    'action' => $action,
                    'start' => $started,
                    'end' => microtime(true),
                    'pid' => getmypid(),
                ]);
            });
        }
    }

    /**
     * Roundcube 1.7: another plugin may abort a deletion via this hook.
     */
    public function message_delete($args)
    {
        $uids = edit_subject_testkit_ctl::uid_list($args['uids'] ?? '');

        if (array_intersect($uids, edit_subject_testkit_ctl::get('abort_hook_uids', []))) {
            $args['abort'] = true;
        }

        return $args;
    }

    /**
     * Another plugin may talk to the server after a message was stored.
     */
    public function message_saved($args)
    {
        if (edit_subject_testkit_ctl::get('noop_in_saved_hook', false)) {
            rcmail::get_instance()->get_storage()->conn->execute('NOOP');
        }

        $gate = edit_subject_testkit_ctl::get('wait_at_gate', '');

        if (is_string($gate) && $gate !== '') {
            edit_subject_testkit_ctl::wait_at_gate($gate);
        }

        if (edit_subject_testkit_ctl::get('exhaust_memory_in_saved_hook', false)) {
            $fill = [];

            while (true) {
                $fill[] = str_repeat('x', 100000);
            }
        }

        return $args;
    }
}

/**
 * Access to the control and observation files of the current user.
 */
class edit_subject_testkit_ctl
{
    const DIR = '/var/roundcube/testctl';

    protected static function base()
    {
        $user = (string) ($_SESSION['username'] ?? '');

        return self::DIR . '/' . preg_replace('/[^a-z0-9@._-]/i', '_', $user);
    }

    public static function enabled()
    {
        return getenv('EDIT_SUBJECT_TESTKIT') === '1';
    }

    public static function get($name, $default = null)
    {
        if (!self::enabled()) {
            return $default;
        }

        $file = self::base() . '.json';
        clearstatcache(true, $file);

        if (!is_readable($file)) {
            return $default;
        }

        $data = json_decode((string) file_get_contents($file), true);

        return is_array($data) && array_key_exists($name, $data) ? $data[$name] : $default;
    }

    public static function observe($entry)
    {
        if (!self::enabled()) {
            return;
        }

        $file = self::base() . '.observed.json';
        $list = is_readable($file) ? json_decode((string) file_get_contents($file), true) : [];
        $list = is_array($list) ? $list : [];
        $list[] = $entry;
        file_put_contents($file, json_encode($list), LOCK_EX);
    }

    /**
     * One line per event, appended in one write: requests of the same user
     * that end at the same moment must not lose each other's lines.
     */
    public static function timeline($entry)
    {
        if (!self::enabled()) {
            return;
        }

        file_put_contents(self::base() . '.timeline.jsonl', json_encode($entry) . "\n", FILE_APPEND | LOCK_EX);
    }

    /**
     * Stay here until the test opens the gate (or 120 s have passed).
     */
    public static function wait_at_gate($name)
    {
        if (!self::enabled()) {
            return;
        }

        $name = preg_replace('/[^a-z0-9_-]/i', '_', $name);
        $marker = self::base() . '.waiting.' . $name;
        $open = self::DIR . '/' . $name . '.open';
        $entered = microtime(true);

        touch($marker);

        while (microtime(true) - $entered < 120) {
            clearstatcache(true, $open);

            if (file_exists($open)) {
                break;
            }

            usleep(20000);
        }

        @unlink($marker);
        self::timeline(['event' => 'gate', 'gate' => $name, 'start' => $entered, 'end' => microtime(true), 'pid' => getmypid()]);
    }

    public static function uid_list($uids)
    {
        if (is_array($uids)) {
            $uids = implode(',', $uids);
        }

        return array_values(array_filter(array_map('intval', explode(',', (string) $uids))));
    }
}

/**
 * Storage driver "estest" (config: storage_driver = 'estest').
 */
class rcube_estest extends rcube_imap
{
    public function __construct()
    {
        parent::__construct();

        if (edit_subject_testkit_ctl::enabled()) {
            $this->conn = new edit_subject_testkit_connection();
        }
    }

    public function save_message($folder, &$message, $headers = '', $is_file = false, $flags = [], $date = null, $binary = false)
    {
        if ($is_file && is_string($message) && is_file($message)) {
            clearstatcache(true, $message);
            edit_subject_testkit_ctl::observe([
                'dir' => dirname(realpath($message)),
                'basename' => basename($message),
                'perms' => sprintf('%04o', fileperms($message) & 0777),
                'size' => filesize($message),
                'headers_param' => $headers !== '' && $headers !== null,
                'flags' => array_values((array) $flags),
                'date' => $date,
            ]);

            if (edit_subject_testkit_ctl::get('corrupt_append', false)) {
                file_put_contents($message, 'X', FILE_APPEND);
            }
        }

        $result = parent::save_message($folder, $message, $headers, $is_file, $flags, $date, $binary);

        if ($result) {
            // another client acts on the original once the copy has arrived;
            // the answer of the APPEND stays the last one Roundcube has
            $answer = $this->conn->result;
            $gone = edit_subject_testkit_ctl::uid_list(edit_subject_testkit_ctl::get('expunge_after_append_uids', []));
            $moved = edit_subject_testkit_ctl::uid_list(edit_subject_testkit_ctl::get('move_after_append_uids', []));

            if ($gone) {
                $this->conn->flag($folder, implode(',', $gone), 'DELETED');
                $this->conn->expunge($folder, implode(',', $gone));
            }

            if ($moved) {
                $this->conn->move(implode(',', $moved), $folder, (string) edit_subject_testkit_ctl::get('move_to', 'Archiv'));
            }

            $this->conn->result = $answer;
        }

        if ($result && edit_subject_testkit_ctl::get('lose_append_answer', false)) {
            return false;
        }

        return $result;
    }

    public function delete_message($uids, $folder = null)
    {
        $list = edit_subject_testkit_ctl::uid_list($uids);

        if (array_intersect($list, edit_subject_testkit_ctl::get('refuse_delete_uids', []))) {
            return false;
        }

        return parent::delete_message($uids, $folder);
    }

    public function expunge_message($uids, $folder = null, $clear_cache = true)
    {
        $list = edit_subject_testkit_ctl::uid_list($uids);

        if (array_intersect($list, edit_subject_testkit_ctl::get('noop_expunge_uids', []))) {
            return true;
        }

        return parent::expunge_message($uids, $folder, $clear_cache);
    }

    public function unset_flag($uids, $flag, $folder = null)
    {
        $list = edit_subject_testkit_ctl::uid_list($uids);

        if (strtoupper((string) $flag) == 'DELETED'
            && array_intersect($list, edit_subject_testkit_ctl::get('vanish_before_unflag_uids', []))
        ) {
            // what the EXPUNGE of another client does to a flagged message
            $this->conn->expunge($folder, implode(',', $list));
        }

        return parent::unset_flag($uids, $flag, $folder);
    }
}

/**
 * IMAP connection of the storage driver "estest": another client may remove
 * messages right before the plugin's commands.
 */
class edit_subject_testkit_connection extends rcube_imap_generic
{
    /** Arguments of connect(), for the connection of the other client */
    private $login = [];

    /** How often the question of expunge_before_fetch was asked so far */
    private $asked = 0;

    /** How many sets of expunge_others_before_fetch have gone so far */
    private $gone = 0;

    /** All lines the server sends, while this is a string */
    private $answer;

    public function connect($host, $user, $password, $options = [])
    {
        $this->login = [$host, $user, $password, $options];

        return parent::connect($host, $user, $password, $options);
    }

    public function execute($command, $arguments = [], $options = 0, $filter = null)
    {
        $ask = function () use ($command, $arguments, $options, $filter) {
            return parent::execute($command, $arguments, $options, $filter);
        };

        return $command == 'UID FETCH' ? $this->after_other_client($arguments, $ask) : $ask();
    }

    public function handlePartBody($mailbox, $id, $is_uid = false, $part = '', $encoding = null, $print = null,
        $file = null, $formatted = false, $max_bytes = 0)
    {
        return $this->after_other_client([$id, "BODY[{$part}]"],
            function () use ($mailbox, $id, $is_uid, $part, $encoding, $print, $file, $formatted, $max_bytes) {
                return parent::handlePartBody($mailbox, $id, $is_uid, $part, $encoding, $print, $file, $formatted, $max_bytes);
            });
    }

    /** Ask the server; if there is something to remove before this question, the other client comes first */
    private function after_other_client($question, $ask)
    {
        $when = edit_subject_testkit_ctl::get('expunge_before_fetch');
        $sets = edit_subject_testkit_ctl::get('expunge_others_before_fetch', []);

        if (is_array($when) && $question == [$when['uid'], $when['items']] && ++$this->asked === $when['nth']) {
            $uids = $when['uid'];
        } elseif (isset($sets[$this->gone])) {
            $uids = $sets[$this->gone++];
        } else {
            return $ask();
        }

        $other = new rcube_imap_generic();
        $expunged = $other->connect(...$this->login)
            && $other->flag($this->selected, $uids, 'DELETED')
            && $other->expunge($this->selected, $uids);
        $other->closeConnection();

        $this->answer = '';
        $result = $ask();
        edit_subject_testkit_ctl::observe(['expunged' => $expunged, 'answer' => $this->answer]);
        $this->answer = null;

        return $result;
    }

    protected function readLine($size = 1024)
    {
        $line = parent::readLine($size);

        if ($this->answer !== null) {
            $this->answer .= $line;
        }

        return $line;
    }
}
