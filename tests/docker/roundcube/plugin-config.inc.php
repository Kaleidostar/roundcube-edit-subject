<?php

/**
 * Options of the edit_subject plugin in a file of their own.
 *
 * compose.yml mounts this as config/edit_subject.inc.php. Roundcube reads
 * that file for a plugin whose own directory has no config.inc.php, after its
 * main configuration, so what is set here wins. Only the host name
 * "rc-pluginfile" gets an option from here. For all the others there is no
 * $config, not even an empty one: for Roundcube that is the same as no file,
 * and the plugin has to work without one. Nothing in here belongs on a real
 * server.
 */

if (strtolower(preg_replace('/:\d+$/', '', (string) ($_SERVER['HTTP_HOST'] ?? ''))) === 'rc-pluginfile') {
    // the main configuration allows more, see config/edit_subject_tests.php
    $config = ['edit_subject_max_message_size' => '1K'];
}
