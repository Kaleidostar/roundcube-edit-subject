<?php

use PHPUnit\Framework\TestCase;

/**
 * Unit tests for config.inc.php.dist (test case 69).
 *
 * Composer creates config.inc.php as a copy of it, and what is set there
 * wins over Roundcube's main configuration. So the file must not set
 * anything until someone removes the "//" in front of an option.
 */
final class ConfigTest extends TestCase
{
    private const FILE = __DIR__ . '/../../config.inc.php.dist';

    public function testNothingIsSetAsDelivered(): void
    {
        require self::FILE;

        // empty, but there: Roundcube reports a file without $config as an error
        $this->assertSame([], $config);
    }

    public function testBothOptionsAreSetWithoutTheSlashes(): void
    {
        $code = preg_replace('~^// (?=\$config\[)~m', '', file_get_contents(self::FILE), -1, $count);
        $this->assertSame(2, $count, 'options named, but commented out');

        eval('?>' . $code);

        $this->assertSame(['edit_subject_keep_original', 'edit_subject_max_message_size'], array_keys($config));
        $this->assertNotNull(edit_subject_engine::size_limit($config['edit_subject_max_message_size']), 'the example is a size');
    }
}
