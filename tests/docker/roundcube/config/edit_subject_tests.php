<?php

/**
 * Roundcube configuration for the edit_subject test environment.
 *
 * Included by the official image from /var/roundcube/config. The runner
 * reaches the same Roundcube container under several host names; each name
 * selects one test scenario. The options in ../plugin-config.inc.php come
 * after these and win. Nothing in here belongs on a real server.
 */

// Logs and temp files go to volumes the test runner can read.
$config['log_driver'] = 'file';
$config['log_dir'] = '/var/roundcube/logs/';
$config['temp_dir'] = '/var/roundcube/temp/';

$config['messages_cache'] = getenv('EDIT_SUBJECT_MESSAGES_CACHE') === '1';

// Keep the defaults of the plugin unless a scenario below changes them.
$config['edit_subject_keep_original'] = false;

$es_test_host = strtolower(preg_replace('/:\d+$/', '', (string) ($_SERVER['HTTP_HOST'] ?? '')));

// IMAP server of a scenario, if it is not the one of the image configuration
$es_test_imap = null;

switch ($es_test_host) {
    // Storage driver from the edit_subject_testkit plugin that can simulate
    // refused deletions, no-op expunges and failing appends.
    case 'rc-sim':
        $config['storage_driver'] = 'estest';
        break;

    // Same server as "rc", but Roundcube ignores the ACL capability, so the
    // plugin cannot check the rights in advance and the server-side ACL
    // decides when the operations are executed.
    case 'rc-noacl':
        $config['imap_disabled_caps'] = ['ACL'];
        break;

    // Server without UIDPLUS in the CAPABILITY list.
    case 'rc-nouidplus':
        $es_test_imap = 'dovecot-nouidplus';
        break;

    // Server with a 256 KiB quota for every account.
    case 'rc-quota':
        $es_test_imap = 'dovecot-quota';
        break;

    // Plugin option edit_subject_keep_original enabled.
    case 'rc-keep':
        $config['edit_subject_keep_original'] = true;
        break;

    // Small complete-message limit for the HTTP-level refusal test, written
    // with a unit as Roundcube's own size options take it (1024 bytes).
    case 'rc-small':
        $config['edit_subject_max_message_size'] = '1K';
        break;

    // A limit that is no size: the default applies, the error log says so.
    case 'rc-badsize':
        $config['edit_subject_max_message_size'] = '1.5M';
        break;

    // Roundcube empties the capability list of the connection after every
    // login (option for IMAP proxies). Its session still remembers UIDPLUS;
    // unless the plugin asks the connection, Roundcube expunges with a plain
    // EXPUNGE from the second edit of a session on (measured with 1.6.21 and
    // 1.7.6). imap_debug must stay off here: it makes Roundcube load the
    // list for its ID command and hides the effect.
    case 'rc-forcecaps':
        $config['imap_force_caps'] = true;
        break;

    // Roundcube does not use LITERAL+: it announces the message of an APPEND
    // and waits for the "+" of the server before it sends it, as it has to
    // with a server that lacks LITERAL+. All Dovecot instances here have it.
    case 'rc-nolit':
        $config['imap_disabled_caps'] = ['LITERAL+'];
        break;

    // The options file of the plugin sets a smaller limit than this one.
    case 'rc-pluginfile':
        $config['edit_subject_max_message_size'] = '1M';
        break;

    // Every address carries a token of the session. Roundcube then looks at
    // that one only and no longer at the request token.
    case 'rc-secureurls':
        $config['use_secure_urls'] = true;
        break;
}

if ($es_test_imap !== null) {
    if (version_compare(RCMAIL_VERSION, '1.6', '<')) {
        // Roundcube 1.4: the port is default_port of the image configuration
        $config['default_host'] = $es_test_imap;
    } else {
        $config['imap_host'] = $es_test_imap . ':31143';
    }
}

unset($es_test_host, $es_test_imap);
