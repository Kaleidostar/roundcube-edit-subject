<?php

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\Attributes\RunInSeparateProcess;
use PHPUnit\Framework\TestCase;

// The few names of Roundcube that edit_subject_storage touches. The values
// of the constants are those of rcube_imap_generic (1.4.15, 1.6.21 and 1.7.6).
if (!class_exists('rcube_imap_generic')) {
    class rcube_imap_generic
    {
        public const ERROR_OK = 0;
        public const ERROR_NO = -1;
        public const ERROR_BAD = -2;
        public const ERROR_UNKNOWN = -4;
    }
}

/**
 * Unit tests for edit_subject_storage: how it reads FETCH responses and
 * what it asks Roundcube before it lets a message be expunged.
 *
 * Roundcube itself is replaced by two small stand-ins that answer with
 * prepared lines; the lines are in the form servers send them.
 */
final class StorageTest extends TestCase
{
    private const DATE = '22-Nov-2026 18:53:07 +0000';

    private StandInImap $imap;
    private edit_subject_storage $store;

    protected function setUp(): void
    {
        $this->imap = new StandInImap();
        $this->store = new edit_subject_storage($this->imap);
    }

    private function line(string $items, int $seq = 1): string
    {
        return "* {$seq} FETCH ({$items})";
    }

    // -- reading FETCH lines (audit M2) -----------------------------------------

    public function testOrdinaryAnswer(): void
    {
        $this->imap->conn->response = $this->line('UID 3 FLAGS (\\Seen $label1) INTERNALDATE "' . self::DATE . '" RFC822.SIZE 667');

        $this->assertSame(
            ['flags' => ['\\Seen', '$label1'], 'internaldate' => self::DATE, 'size' => 667],
            $this->store->message_info('INBOX', 3)
        );
        $this->assertTrue($this->store->exists('INBOX', 3));
        $this->assertFalse($this->store->exists('INBOX', 4));
        $this->assertNull($this->store->message_info('INBOX', 4));
    }

    public static function keywordsThatLookLikeItems(): array
    {
        $date = 'INTERNALDATE "' . self::DATE . '"';

        return [
            'size keyword, server order of Dovecot' => ["UID 3 FLAGS (RFC822.SIZE 5) {$date} RFC822.SIZE 667", ['RFC822.SIZE', '5']],
            'size keyword, flags first' => ["FLAGS (RFC822.SIZE 5 \\Seen) UID 3 {$date} RFC822.SIZE 667", ['RFC822.SIZE', '5', '\\Seen']],
            'uid keyword, flags first' => ["FLAGS (UID 999) UID 3 {$date} RFC822.SIZE 667", ['UID', '999']],
            'all item names as keywords' => ["FLAGS (UID 9 FLAGS INTERNALDATE NIL RFC822.SIZE 1) RFC822.SIZE 667 {$date} UID 3", ['UID', '9', 'FLAGS', 'INTERNALDATE', 'NIL', 'RFC822.SIZE', '1']],
            'with MODSEQ list' => ["UID 3 MODSEQ (4711) FLAGS (a[b a=b) {$date} RFC822.SIZE 667", ['a[b', 'a=b']],
            'no flags' => ["UID 3 FLAGS () {$date} RFC822.SIZE 667", []],
            'lower case item names' => ["uid 3 flags (\\Seen) internaldate \"" . self::DATE . '" rfc822.size 667', ['\\Seen']],
        ];
    }

    /** @dataProvider keywordsThatLookLikeItems */
    #[DataProvider('keywordsThatLookLikeItems')]
    public function testKeywordsAreNeverTakenForItems(string $items, array $flags): void
    {
        $this->imap->conn->response = $this->line($items);

        $this->assertSame(
            ['flags' => $flags, 'internaldate' => self::DATE, 'size' => 667],
            $this->store->message_info('INBOX', 3)
        );
        $this->assertTrue($this->store->exists('INBOX', 3));
    }

    public static function linesAboutOtherMessages(): array
    {
        return [
            'unsolicited flags without UID, keywords UID 123' => ['* 7 FETCH (FLAGS (\\Seen UID 123))'],
            'flags first, keywords UID 123, real UID 7' => ['* 7 FETCH (FLAGS (\\Seen UID 123) UID 7)'],
            'UID first, keywords UID 123' => ['* 7 FETCH (UID 7 FLAGS (\\Seen UID 123))'],
            'keyword $UID' => ['* 7 FETCH (FLAGS ($UID 123))'],
            'nested twice' => ['* 7 FETCH (FLAGS (x) MODSEQ ((UID 123)))'],
            'quoted string holding the text' => ['* 7 FETCH (UID 7 X-ITEM "UID 123")'],
            'no FETCH line' => ['* 123 EXISTS'],
            'UID is no number' => ['* 7 FETCH (UID 123x)'],
        ];
    }

    /**
     * After the original has been expunged, no line about another message
     * may make it look alive: the copy would be rolled back and both
     * versions would be gone.
     */
    /** @dataProvider linesAboutOtherMessages */
    #[DataProvider('linesAboutOtherMessages')]
    public function testGoneMessageIsNotSeenInOtherLines(string $line): void
    {
        $this->imap->conn->response = $line;

        $this->assertFalse($this->store->exists('INBOX', 123));
        $this->assertNull($this->store->message_info('INBOX', 123));
    }

    public static function linesNotUnderstood(): array
    {
        return [
            'list not closed' => ['* 7 FETCH (UID 123 FLAGS (\\Seen'],
            'text after the list' => ['* 7 FETCH (UID 7) UID 123'],
            'odd number of items' => ['* 7 FETCH (FLAGS (\\Seen) UID 123 UID)'],
            'item given twice' => ['* 7 FETCH (UID 7 UID 123)'],
        ];
    }

    /**
     * A line that is not understood is no information at all: the message
     * is neither there nor gone (second audit, test case 48). "Gone" would
     * let a copy be taken for removed, "there" would roll it back.
     */
    /** @dataProvider linesNotUnderstood */
    #[DataProvider('linesNotUnderstood')]
    public function testLineNotUnderstoodIsNoInformation(string $line): void
    {
        $this->imap->conn->response = $line;

        $this->assertNull($this->store->exists('INBOX', 123));
        $this->assertNull($this->store->message_info('INBOX', 123));

        // and it does not hide a line that is understood
        $this->imap->conn->response = $line . "\r\n* 9 FETCH (UID 123)";
        $this->assertTrue($this->store->exists('INBOX', 123));
    }

    public function testAnswerWithALiteralIsNotRead(): void
    {
        // Roundcube hands over a line with a literal in one piece, data
        // included. The data may be anything, here text of a message.
        $this->imap->conn->raw_response = "* 7 FETCH (UID 7 BODY[HEADER.FIELDS (SUBJECT)] {40}\r\n"
            . "Subject: x\r\n* 9 FETCH (UID 123)\r\n\r\n)";

        $this->assertSame([], edit_subject_storage::fetch_items($this->imap->conn->raw_response, $complete));
        $this->assertFalse($complete);
        $this->assertNull($this->store->exists('INBOX', 123), 'text inside a literal is no FETCH line');
        $this->assertNull($this->store->exists('INBOX', 7));
        $this->assertNull($this->store->message_info('INBOX', 123));

        // a literal announced where the response ends: the line is not closed
        $this->imap->conn->raw_response = '* 7 FETCH (UID 7 X-ITEM {12}';
        $this->assertNull($this->store->exists('INBOX', 7));
    }

    public static function flagLists(): array
    {
        return [
            'system flags and keywords' => ['\\Seen \\Answered $label1 $Forwarded Junk', true],
            'what Dovecot accepts as keywords' => ['x} } a&b a/b a#b a+b a:b a;b a<b a>b a?b a@b a^b a`b a|b a,b a.b a!b a$b a-b ~x a[b a=b +FLAGS - $ 0 NIL UID', true],
            'quoted, but an atom' => ['"Junk"', true],
            'quoted with a space' => ['\\Seen "a b"', false],
            'quoted with a parenthesis' => ['"x) y"', false],
            'empty string' => ['\\Seen ""', false],
            'a list inside' => ['\\Seen (nested)', false],
            'two backslashes' => ['\\\\Seen', false],
            'backslash inside' => ['"a\\\\b"', false],
            'closing bracket' => ['a]b', false],
            'wildcards' => ['\\*', false],
            '8-bit' => ["k\xC3\xA9y", false],
        ];
    }

    /**
     * Roundcube writes the flags into the APPEND command as they are; only
     * what RFC 3501 calls a flag may get there (test case 48).
     */
    /** @dataProvider flagLists */
    #[DataProvider('flagLists')]
    public function testFlagsMustBeAtoms(string $flags, bool $usable): void
    {
        $this->imap->conn->response = $this->line("UID 3 FLAGS ({$flags}) INTERNALDATE \"" . self::DATE . '" RFC822.SIZE 667');

        $info = $this->store->message_info('INBOX', 3);

        $this->assertSame($usable, $info !== null);
        $this->assertTrue($this->store->exists('INBOX', 3), 'the message is there either way');
    }

    public function testTheRightLineIsFoundAmongOthers(): void
    {
        $this->imap->conn->response = implode("\r\n", [
            '* 7 FETCH (FLAGS (\\Seen UID 123))',
            '* 2 FETCH (UID 5 FLAGS (\\Answered) INTERNALDATE "' . self::DATE . '" RFC822.SIZE 100)',
            '* 9 FETCH (UID 123 FLAGS (\\Flagged) INTERNALDATE "' . self::DATE . '" RFC822.SIZE 4321)',
        ]);

        $this->assertSame(4321, $this->store->message_info('INBOX', 123)['size']);
        $this->assertSame(['\\Flagged'], $this->store->message_info('INBOX', 123)['flags']);
    }

    public function testIncompleteAnswerIsNoInformation(): void
    {
        $this->imap->conn->response = $this->line('UID 3 FLAGS (\\Seen) RFC822.SIZE 667');
        $this->assertNull($this->store->message_info('INBOX', 3), 'no INTERNALDATE');

        $this->imap->conn->response = $this->line('UID 3 FLAGS \\Seen INTERNALDATE "' . self::DATE . '" RFC822.SIZE 667 X Y');
        $this->assertNull($this->store->message_info('INBOX', 3), 'FLAGS is no list');

        $this->imap->conn->response = $this->line('UID 3 FLAGS (\\Seen) INTERNALDATE "' . self::DATE . '" RFC822.SIZE big');
        $this->assertNull($this->store->message_info('INBOX', 3), 'size is no number');
    }

    public function testFailedCommandIsUnknown(): void
    {
        // the lines before the NO would be enough for an answer
        $this->imap->conn->code = rcube_imap_generic::ERROR_NO;
        $this->imap->conn->response = $this->line('UID 3 FLAGS (\\Seen) INTERNALDATE "' . self::DATE . '" RFC822.SIZE 667');

        $this->assertNull($this->store->exists('INBOX', 3));
        $this->assertNull($this->store->message_info('INBOX', 3));
    }

    // -- UIDPLUS (audit H1) --------------------------------------------------------

    public function testUidplusNeedsTheSessionAndTheConnection(): void
    {
        $this->assertTrue($this->store->has_uidplus());

        // imap_force_caps, or a capability that went away: Roundcube's
        // cached answer still says yes, the connection says no
        $this->imap->conn->capabilities = [];
        $this->assertFalse($this->store->has_uidplus());

        $this->imap->conn->capabilities = ['UIDPLUS'];
        $this->imap->session_capabilities = [];
        $this->assertFalse($this->store->has_uidplus());

        $this->imap->session_capabilities = ['UIDPLUS'];
        $this->imap->connected = false;
        $this->assertFalse($this->store->has_uidplus());
    }

    public function testNothingIsDeletedWithoutUidplusOnTheConnection(): void
    {
        $this->imap->conn->capabilities = [];

        $this->assertFalse($this->store->delete('INBOX', 5));
        $this->assertSame([], $this->imap->deleted, 'delete_message() of Roundcube is not called');

        $this->imap->conn->capabilities = ['UIDPLUS'];
        $this->assertTrue($this->store->delete('INBOX', 5));
        $this->assertSame([[5, 'INBOX']], $this->imap->deleted);
    }

    // -- the folder stays the same (audit N11) ------------------------------------

    public function testFolderCreatedAgainIsNotTouched(): void
    {
        $this->imap->conn->response = $this->line('UID 5');
        $this->assertTrue($this->store->exists('INBOX', 5));

        // same name, other UIDVALIDITY: UID 5 is another message now
        $this->imap->conn->uidvalidity = 1700000002;
        $this->imap->conn->selected = null;

        $this->assertNull($this->store->exists('INBOX', 5));
        $this->assertNull($this->store->message_info('INBOX', 5));
        $this->assertFalse($this->store->fetch_header('INBOX', 5));
        $this->assertFalse($this->store->delete('INBOX', 5));
        $this->assertSame([], $this->imap->deleted);
        $this->assertFalse($this->store->unflag_deleted('INBOX', 5));
        $this->assertSame([], $this->imap->unflagged, 'no flag of a message in the new folder is touched');
    }

    public function testUnflagInTheFolderAsItWas(): void
    {
        $this->assertTrue($this->store->unflag_deleted('INBOX', 5));
        $this->assertSame([[5, 'DELETED', 'INBOX']], $this->imap->unflagged);
    }

    // -- APPEND (audit N10, N11) ---------------------------------------------------

    public function testAppendReturnsTheUid(): void
    {
        $this->assertTrue($this->store->exists('INBOX', 1) !== null);
        $this->imap->save_result = '17';
        $this->imap->conn->result = '[APPENDUID 1700000001 17] Append completed.';

        $this->assertSame(17, $this->store->append('INBOX', '/nonexistent', ['\\Seen', '$label1'], self::DATE));
        $this->assertTrue($this->store->append_confirmed(), 'named for this folder: it is the copy');
        $this->assertSame(['\\Seen', '$label1'], $this->imap->saved[0]['flags']);
        $this->assertSame('22-Nov-2026 18:53:07 +0000', $this->imap->saved[0]['date']->format('d-M-Y H:i:s O'));
        $this->assertSame('\\Seen', $this->imap->saved[0]['map']['\\SEEN'], 'flags of the message map to themselves');
        $this->assertArrayNotHasKey('\\SEEN', $this->imap->conn->flags, 'the flag map is restored');
    }

    public function testAppendIntoAnotherIncarnationOfTheFolderHasNoUsableUid(): void
    {
        $this->store->exists('INBOX', 1);
        $this->imap->save_result = '17';
        $this->imap->conn->result = '[APPENDUID 1700000002 17] Append completed.';

        $this->assertTrue($this->store->append('INBOX', '/nonexistent', [], self::DATE));
        $this->assertFalse($this->store->append_confirmed());
    }

    public function testAppendUidWithoutItsAnswerIsNotConfirmed(): void
    {
        // Second audit, test case 46: another plugin has sent a command in
        // the message_saved hook, the answer of the APPEND is gone. The UID
        // is passed on, but nobody knows for which folder it was named.
        $this->store->exists('INBOX', 1);
        $this->imap->conn->result = '[APPENDUID 1700000001 17] Append completed.';
        $this->store->append('INBOX', '/nonexistent', [], self::DATE);
        $this->assertTrue($this->store->append_confirmed());

        $this->imap->save_result = '18';
        $this->imap->conn->result = 'NOOP completed.';

        $this->assertSame(18, $this->store->append('INBOX', '/nonexistent', [], self::DATE));
        $this->assertFalse($this->store->append_confirmed(), 'and the confirmation of an earlier append does not carry over');

        // an answer for another UID confirms nothing either
        $this->imap->conn->result = '[APPENDUID 1700000001 17] Append completed.';
        $this->assertSame(18, $this->store->append('INBOX', '/nonexistent', [], self::DATE));
        $this->assertFalse($this->store->append_confirmed());
    }

    public function testRefusedAppendIsAnError(): void
    {
        $this->imap->save_result = false;
        $this->imap->error_code = rcube_imap_generic::ERROR_NO;
        $this->assertFalse($this->store->append('INBOX', '/nonexistent', [], self::DATE));
    }

    public function testBadDuringAppendLeavesItOpen(): void
    {
        // Roundcube reports BAD for an untagged "* BAD" while the command
        // is running as well; the message may have been stored then
        $this->imap->save_result = false;
        $this->imap->error_code = rcube_imap_generic::ERROR_BAD;
        $this->assertNull($this->store->append('INBOX', '/nonexistent', [], self::DATE));
    }

    public function testAppendWithoutAnAnswerIsUnknown(): void
    {
        // connection lost or timed out after the message was sent
        $this->imap->save_result = false;
        $this->imap->error_code = rcube_imap_generic::ERROR_UNKNOWN;
        $this->assertNull($this->store->append('INBOX', '/nonexistent', [], self::DATE));

        // no error recorded at all: Roundcube gave up while sending
        $this->imap->error_code = rcube_imap_generic::ERROR_OK;
        $this->assertNull($this->store->append('INBOX', '/nonexistent', [], self::DATE));
    }

    public function testHeaderIsFetchedWithALimit(): void
    {
        $this->store->fetch_header('INBOX', 5, 4194305);
        $this->store->fetch_header('INBOX', 5);

        $this->assertSame([['HEADER', 4194305], ['HEADER', 0]], $this->imap->conn->parts);
    }

    public function testBodyIsFetchedWithALimitThatHoldsForTheFile(): void
    {
        // test case 52
        // The server ignores the partial fetch and sends 3 MB
        $this->imap->conn->body_literal = str_repeat('B', 3 * 1024 * 1024);
        $path = tempnam(sys_get_temp_dir(), 'es-cap');
        $fp = fopen($path, 'r+b');

        try {
            $this->assertTrue($this->store->fetch_body('INBOX', 5, $fp, 1000));
            fflush($fp);
            $this->assertSame(['TEXT', 1000], end($this->imap->conn->parts), 'partial fetch asked for');
            $this->assertSame(1000, fstat($fp)['size'], 'nothing beyond the limit in the file');
            $this->assertTrue($this->imap->conn->write_ended, 'Roundcube reads the literal to its end');

            // the limit ends with the fetch
            $this->assertSame(1, fwrite($fp, 'Z'));

            // without a limit everything arrives
            ftruncate($fp, 0);
            rewind($fp);
            $this->store->fetch_body('INBOX', 5, $fp);
            fflush($fp);
            $this->assertSame(3 * 1024 * 1024, fstat($fp)['size']);
            $this->assertSame(['TEXT', 0], end($this->imap->conn->parts));

            // a body that fits arrives completely
            $this->imap->conn->body_literal = str_repeat('C', 999);
            ftruncate($fp, 0);
            rewind($fp);
            $this->store->fetch_body('INBOX', 5, $fp, 1000);
            fflush($fp);
            $this->assertSame(999, fstat($fp)['size']);
        } finally {
            fclose($fp);
            unlink($path);
        }
    }

    public function testLimitHoldsWhenTheBodyArrivesLineByLine(): void
    {
        // test case 52; Roundcube 1.4 writes the literal line by line, not
        // in chunks of 1 MB. The file is filled up to the limit all the same,
        // so the caller sees that there was more (test case 66).
        $this->imap->conn->body_literal = str_repeat(str_repeat('L', 76) . "\r\n", 100);
        $this->imap->conn->by_line = true;
        $path = tempnam(sys_get_temp_dir(), 'es-cap');
        $fp = fopen($path, 'r+b');

        try {
            $this->store->fetch_body('INBOX', 5, $fp, 1000);
            fflush($fp);

            $this->assertSame(1000, fstat($fp)['size'], '12 lines of 78 bytes and the start of the 13th');
            $this->assertTrue($this->imap->conn->write_ended);
        } finally {
            fclose($fp);
            unlink($path);
        }
    }

    public function testHeaderAfterALostConnectionIsNoHeader(): void
    {
        $this->assertSame("Subject: x\r\n\r\n", $this->store->fetch_header('INBOX', 5));

        // Roundcube returns what it had read when the connection broke
        $this->imap->alive = false;
        $this->assertFalse($this->store->fetch_header('INBOX', 5));
    }

    public function testReadOnlyFolder(): void
    {
        $this->assertFalse($this->store->read_only('INBOX'));

        $this->imap->conn->read_write = false;
        $this->imap->conn->selected = null;
        $this->assertTrue($this->store->read_only('INBOX'));
    }

    // -- the answer names a removal (fourth audit, test case 63) -----------------

    /** What stands behind the FETCH line of message number 2 with the UID 3 */
    public static function removalsOfTheMessage(): array
    {
        return [
            'its number' => ['* 2 EXPUNGE'],
            'its number after the one before it went' => ["* 1 EXPUNGE\r\n* 1 EXPUNGE"],
            'its number after one behind it went' => ["* 3 EXPUNGE\r\n* 2 EXPUNGE"],
            'its number, others follow' => ["* 2 EXPUNGE\r\n* 2 EXPUNGE\r\n* 1 EXPUNGE"],
            'its UID' => ['* VANISHED 3'],
            'its UID among others' => ['* VANISHED 1,3,5:9'],
            'a range with its UID' => ['* VANISHED 7,2:4'],
            'a range that begins with it' => ['* VANISHED 3:4'],
            'a range that ends with it, larger number first' => ['* VANISHED 3:1'],
        ];
    }

    /**
     * Another client has removed the message, but this connection still
     * shows it: Dovecot answers the FETCH and names the removal in the same
     * answer. Taking the FETCH line alone, the plugin deleted the original
     * although the copy was gone, or kept both versions.
     */
    /** @dataProvider removalsOfTheMessage */
    #[DataProvider('removalsOfTheMessage')]
    public function testRemovalNamedInTheSameAnswerCounts(string $removal): void
    {
        $this->imap->conn->response = $this->line('UID 3', 2) . "\r\n{$removal}\r\n* 0 RECENT";
        $this->assertFalse($this->store->exists('INBOX', 3));

        $info = 'UID 3 FLAGS (\\Seen) INTERNALDATE "' . self::DATE . '" RFC822.SIZE 667';
        $this->imap->conn->response = $this->line($info, 2) . "\r\n{$removal}";
        $this->assertNull($this->store->message_info('INBOX', 3));
    }

    /** The same place, but the message stays */
    public static function removalsOfOtherMessages(): array
    {
        return [
            'the one before it' => ['* 1 EXPUNGE'],
            'the one behind it' => ['* 3 EXPUNGE'],
            'a number that begins like its own' => ['* 21 EXPUNGE'],
            'the one before it, then the one that has its number now' => ["* 1 EXPUNGE\r\n* 2 EXPUNGE"],
            'a hundred behind it' => [implode("\r\n", array_fill(0, 100, '* 3 EXPUNGE'))],
            'UIDs on both sides' => ['* VANISHED 1:2,4:300'],
            'UIDs that begin or end like its own' => ['* VANISHED 13,30:33'],
        ];
    }

    /**
     * In a folder many users work in every answer names a removal. When the
     * plugin asked again each time and gave up after the third answer, both
     * versions of the message stayed (load tests of 25.12.2026).
     */
    /** @dataProvider removalsOfOtherMessages */
    #[DataProvider('removalsOfOtherMessages')]
    public function testRemovalOfAnotherMessageChangesNothing(string $removal): void
    {
        $this->imap->conn->response = $this->line('UID 3', 2) . "\r\n{$removal}";
        $this->assertTrue($this->store->exists('INBOX', 3));

        $info = 'UID 3 FLAGS (\\Seen) INTERNALDATE "' . self::DATE . '" RFC822.SIZE 667';
        $this->imap->conn->response = $this->line($info, 2) . "\r\n{$removal}";
        $this->assertSame(667, $this->store->message_info('INBOX', 3)['size']);
        $this->assertCount(2, $this->imap->conn->asked, 'one question each');
    }

    public function testOnlyRemovalsBehindTheMessageAreItsOwn(): void
    {
        // the number is given to the message only after that removal
        $this->imap->conn->response = "* 2 EXPUNGE\r\n" . $this->line('UID 3', 2);
        $this->assertTrue($this->store->exists('INBOX', 3));
        $this->imap->conn->response = "* VANISHED 7\r\n" . $this->line('UID 3', 2);
        $this->assertTrue($this->store->exists('INBOX', 3));

        // several messages, one of them in a line that is not understood
        $this->imap->conn->response = implode("\r\n", [
            $this->line('UID 3', 2), '* 4 FETCH (UID 5', $this->line('UID 6', 5), '* 2 EXPUNGE', $this->line('UID 7', 5), '* 4 EXPUNGE',
        ]);
        $this->assertNull($this->store->exists('INBOX', 3), 'gone, but not every line was understood');
        $this->assertNull($this->store->exists('INBOX', 6), 'number 5 at first, 4 when it went');
        $this->assertTrue($this->store->exists('INBOX', 7));

        // keywords may be named like that as well
        $this->imap->conn->response = "* 7 EXISTS\r\n" . $this->line('FLAGS (EXPUNGE VANISHED) UID 3');
        $this->assertTrue($this->store->exists('INBOX', 3));
    }

    // -- the message arrives incompletely (fourth audit, test cases 66 and 67) ----

    public static function headerBlocks(): array
    {
        return [
            // block, size of the message, limit, complete
            'complete' => ["Subject: x\r\n\r\n", 500, 1000, true],
            'complete, bare line feeds' => ["Subject: x\n\n", 500, 1000, true],
            'message starts with the empty line' => ["\r\n", 500, 1000, true],
            'the whole message, no empty line' => ["Subject: x\r\n", 12, 1000, true],
            'cut at the limit' => ['Subject: x', 500, 10, true],
            'ends within a line' => ['Subject: x', 500, 1000, false],
            'ends behind a line' => ["Subject: x\r\n", 500, 1000, false],
            'ends within the empty line' => ["Subject: x\r\n\r", 500, 1000, false],
            'size of the message not known' => ["Subject: x\r\n", 0, 1000, false],
            'nothing of the literal' => ['', 500, 1000, false],
        ];
    }

    /**
     * Roundcube 1.6 and 1.7 return what they have when the server falls
     * silent within the data. The rest of the header, text of the sender,
     * would then be read as the answer to the next command.
     */
    /** @dataProvider headerBlocks */
    #[DataProvider('headerBlocks')]
    public function testIncompleteHeaderEndsTheConnection(string $block, int $size, int $limit, bool $complete): void
    {
        $this->imap->conn->header_block = $block;
        $this->imap->conn->response = $this->line('UID 5');

        $this->assertSame($complete ? $block : false, $this->store->fetch_header('INBOX', 5, $limit, $size));
        $this->assertSame(!$complete, $this->imap->conn->closed);

        // nothing is asked, let alone deleted, on a connection given up
        $this->assertSame($complete ? true : null, $this->store->exists('INBOX', 5));
        $this->assertSame($complete, $this->store->delete('INBOX', 5));
        $this->assertCount($complete ? 1 : 0, $this->imap->deleted);
    }

    public function testNoHeaderAtAllLeavesTheConnectionOpen(): void
    {
        // the message is gone: that is an answer, not an interruption
        // (Dovecot says NIL at first and sends no FETCH line later on)
        foreach ([null, false] as $answer) {
            $this->imap->conn->header_block = $answer;

            $this->assertIsNotString($this->store->fetch_header('INBOX', 5, 1000, 500));
            $this->assertFalse($this->imap->conn->closed);
        }
    }

    public function testBodyThatStopsEarlyEndsTheConnection(): void
    {
        // the limit is one byte more than the body should have
        foreach ([1000 => false, 999 => false, 998 => true, 1 => true, 0 => true] as $bytes => $closed) {
            $imap = new StandInImap();
            $imap->conn->body_literal = str_repeat('B', $bytes);
            $fp = $this->file_with('header');

            (new edit_subject_storage($imap))->fetch_body('INBOX', 5, $fp, 1000);
            $this->assertSame(strlen('header') + $bytes, fstat($fp)['size']);
            $this->assertSame($closed, $imap->conn->closed, "{$bytes} of 999 bytes");
            fclose($fp);
        }

        // a body of a message without one, and a fetch without a limit
        foreach ([1, 0] as $limit) {
            $imap = new StandInImap();
            $fp = $this->file_with('header');
            (new edit_subject_storage($imap))->fetch_body('INBOX', 5, $fp, $limit);
            $this->assertFalse($imap->conn->closed, "limit {$limit}");
            fclose($fp);
        }
    }

    public function testBodyThatCannotBeWrittenEndsTheConnection(): void
    {
        // On a full disk Roundcube stops within the literal, and the rest of
        // the body is still to come - also if not a single byte got into the
        // file. Only a literal that was read to its end, here in one piece,
        // leaves the connection in order.
        foreach ([[30000, false, true], [3000, false, false], [30000, true, true], [3000, true, true]] as [$lines, $by_line, $closed]) {
            $imap = new StandInImap();
            $imap->conn->by_line = $by_line;
            $imap->conn->body_literal = str_repeat(str_repeat('L', 76) . "\r\n", $lines);
            $fp = fopen('/dev/full', 'r+b');

            (new edit_subject_storage($imap))->fetch_body('INBOX', 5, $fp, strlen($imap->conn->body_literal) + 1);
            $this->assertFalse($imap->conn->write_ended, 'nothing can be written');
            $this->assertSame($closed, $imap->conn->closed, "{$lines} lines, " . ($by_line ? 'line by line' : 'in chunks'));
            fclose($fp);
        }
    }

    public function testNoBodyOfAMessageThatIsGoneLeavesTheConnectionOpen(): void
    {
        // Dovecot answers NIL to both requests when another client has just
        // removed the message. NIL alone says nothing about the body.
        foreach ([[null, '', false], ['', '', true], [null, 'body', true]] as [$first_byte, $body, $closed]) {
            $imap = new StandInImap();
            $imap->conn->first_byte = $first_byte;
            $imap->conn->body_literal = $body;
            $fp = $this->file_with('header');

            $this->assertTrue((new edit_subject_storage($imap))->fetch_body('INBOX', 5, $fp, 1000));
            $this->assertSame($closed, $imap->conn->closed, var_export([$first_byte, $body], true));
            fclose($fp);
        }
    }

    public function testServerReadsTheWholeMessageBeforeTheBodyIsFetched(): void
    {
        // Dovecot ends the body where the size in the name of its Maildir
        // file says so - unless it had to look at the MIME parts before. The
        // order of the two requests is what counts; the integration test
        // shows the effect.
        $fp = $this->file_with('');
        $this->store->fetch_body('INBOX', 5, $fp, 1000);
        fclose($fp);

        $this->assertSame([
            ['1', [5], 1],
            ['TEXT', [5], 1000],
        ], $this->imap->conn->asked);
    }

    public function testNoBodyOfAMessageTheServerDoesNotRead(): void
    {
        // Refused, or the message is gone: without the first request the
        // body might end too early unnoticed (see above)
        $this->imap->conn->first_byte = false;
        $this->imap->conn->body_literal = 'body';
        $fp = $this->file_with('header');

        $this->assertFalse($this->store->fetch_body('INBOX', 5, $fp, 1000));
        $this->assertSame([['1', 1]], $this->imap->conn->parts, 'the body is not asked for');
        $this->assertSame(strlen('header'), fstat($fp)['size']);
        $this->assertFalse($this->imap->conn->closed, 'nothing was cut off');

        // the limit does not outlive the request
        $this->assertSame(1001, fwrite($fp, str_repeat('x', 1001)));
        fflush($fp);
        $this->assertSame(strlen('header') + 1001, fstat($fp)['size']);
        fclose($fp);
    }

    public function testEmptyFirstPartIsAnAnswer(): void
    {
        // "{0}" and NIL
        foreach (['', null] as $first_byte) {
            $imap = new StandInImap();
            $imap->conn->first_byte = $first_byte;
            $imap->conn->body_literal = 'body';
            $fp = $this->file_with('');

            $this->assertTrue((new edit_subject_storage($imap))->fetch_body('INBOX', 5, $fp, 5));
            $this->assertSame(4, fstat($fp)['size']);
            fclose($fp);
        }
    }

    // -- checks no test asked for until the fourth audit (test case 70) -------------

    /**
     * Without its write filter the limit would only be a request to the
     * server, so nothing is fetched then.
     *
     * @runInSeparateProcess
     */
    #[RunInSeparateProcess]
    public function testNoBodyWithoutTheWriteFilter(): void
    {
        // PHP refuses the filter: the name is taken by one that never starts
        $this->assertTrue(stream_filter_register(edit_subject_write_cap::NAME, RefusingFilter::class));
        $this->imap->conn->body_literal = 'body';
        $fp = $this->file_with('');

        $this->assertFalse($this->store->fetch_body('INBOX', 5, $fp, 1000));
        $this->assertSame([], $this->imap->conn->asked);
        $this->assertSame(0, fstat($fp)['size']);
        fclose($fp);
    }

    public function testQuotedStringWithoutAnEndIsNoInformation(): void
    {
        // Reading on behind the end of the line would never stop. The time
        // limit (CPU time) ends the whole run then.
        set_time_limit(20);

        try {
            foreach (['UID 123 X-ITEM "abc', 'UID 123 X-ITEM "abc\\', 'UID 123 X-ITEM "'] as $items) {
                $this->imap->conn->response = "* 7 FETCH ({$items}";
                $this->assertNull($this->store->exists('INBOX', 123), $items);
                $this->assertNull($this->store->message_info('INBOX', 123), $items);
            }
        } finally {
            set_time_limit(0);
        }
    }

    public function testRightsThatCannotBeReadAreNoRights(): void
    {
        $this->assertNull($this->store->rights('INBOX'), 'server without ACL: nothing to check');

        $this->imap->session_capabilities = ['UIDPLUS', 'ACL'];
        $this->imap->my_rights = ['l', 'r', 'i'];
        $this->assertSame(['l', 'r', 'i'], $this->store->rights('INBOX'));

        // MYRIGHTS failed: "no rights", not "no ACL"
        $this->imap->my_rights = null;
        $this->assertSame([], $this->store->rights('INBOX'));
    }

    public function testRefusedDeletionIsReported(): void
    {
        // A copy this connection has never seen counts as removed only if
        // the server has accepted its deletion
        $this->imap->delete_result = false;

        $this->assertFalse($this->store->delete('INBOX', 5));
        $this->assertSame([[5, 'INBOX']], $this->imap->deleted);
    }

    /** @return resource An open file that holds $content, removed when it is closed */
    private function file_with(string $content)
    {
        $fp = tmpfile();
        fwrite($fp, $content);

        return $fp;
    }
}

/**
 * A filter of that name exists, but it cannot be put on a stream.
 */
final class RefusingFilter extends php_user_filter
{
    public function onCreate(): bool
    {
        return false;
    }
}

/**
 * Stands in for rcube_imap.
 */
final class StandInImap
{
    public StandInConn $conn;
    public array $session_capabilities = ['UIDPLUS'];
    public bool $connected = true;
    public $save_result = '17';
    public int $error_code = 0;
    public array $saved = [];
    public array $deleted = [];
    public bool $delete_result = true;
    public array $unflagged = [];
    public bool $alive = true;
    public ?array $my_rights = null;        // answer to MYRIGHTS, NULL if it failed

    public function __construct()
    {
        $this->conn = new StandInConn();
    }

    public function is_connected()
    {
        return $this->alive && !$this->conn->closed;
    }

    public function unset_flag($uids, $flag, $folder = null)
    {
        $this->unflagged[] = [$uids, $flag, $folder];

        return true;
    }

    public function get_capability($name)
    {
        return in_array($name, $this->session_capabilities, true);
    }

    public function check_connection()
    {
        return $this->connected && !$this->conn->closed;    // a request never reconnects
    }

    public function save_message($folder, &$message, $headers = '', $is_file = false, $flags = [], $date = null, $binary = false)
    {
        $this->saved[] = ['folder' => $folder, 'flags' => $flags, 'date' => $date, 'map' => $this->conn->flags];

        return $this->save_result;
    }

    public function delete_message($uids, $folder = null)
    {
        $this->deleted[] = [$uids, $folder];

        return $this->delete_result;
    }

    public function my_rights($folder)
    {
        return $this->my_rights;
    }

    public function get_error_code()
    {
        return $this->error_code;
    }

    public function get_error_str()
    {
        return '';
    }
}

/**
 * Stands in for rcube_imap_generic.
 */
final class StandInConn
{
    public array $flags = ['SEEN' => '\\Seen', 'DELETED' => '\\Deleted'];
    public array $data = [];
    public $result = '';
    public $selected = null;
    public array $capabilities = ['UIDPLUS'];
    public int $uidvalidity = 1700000001;
    public bool $read_write = true;
    public string $response = '';
    public ?string $raw_response = null;    // handed over as it is, like a line with a literal
    public int $code = 0;
    public array $parts = [];
    public array $asked = [];               // [command, arguments, options] of every execute()
    public $first_byte = 'x';               // answer to the request before the body: BODY[1]<0.1>
    public $header_block = "Subject: x\r\n\r\n";
    public string $body_literal = '';       // what the server sends for BODY[TEXT]
    public bool $by_line = false;           // write it to the file line by line, as Roundcube 1.4 does
    public bool $closed = false;            // closeConnection() was called
    public ?bool $write_ended = null;       // whether the whole literal was written, NULL if none was fetched

    public function select($folder)
    {
        if ($this->selected !== $folder) {
            $this->data = ['UIDVALIDITY' => $this->uidvalidity, 'READ-WRITE' => $this->read_write];
            $this->selected = $folder;
        }

        return true;
    }

    public function getCapability($name)
    {
        return in_array($name, $this->capabilities, true);
    }

    /** Like rcube_imap_generic::execute() with a filter: matching lines only */
    public function execute($command, $arguments = [], $options = 0, $filter = null)
    {
        $this->asked[] = [$command, $arguments, $options];

        if ($this->raw_response !== null) {
            return [$this->code, $this->raw_response];
        }

        $lines = array_filter(explode("\r\n", $this->response), fn ($l) => !$filter || preg_match($filter, $l . "\r\n"));

        return [$this->code, implode("\r\n", $lines)];
    }

    public function handlePartBody($mailbox, $id, $is_uid = false, $part = '', $encoding = null, $print = null,
        $file = null, $formatted = false, $max_bytes = 0)
    {
        $this->parts[] = [$part, $max_bytes];
        $this->asked[] = [$part, [$id], $max_bytes];

        if ($part === '1') {
            return $this->first_byte;
        }

        if ($file) {
            // like Roundcube: the literal in chunks of 1 MB (1.6 and 1.7)
            // or line by line (1.4), stop at the first write that fails;
            // the server decides the length
            $chunks = $this->by_line
                ? preg_split('/(?<=\n)/', $this->body_literal, -1, PREG_SPLIT_NO_EMPTY)
                : ($this->body_literal === '' ? [] : str_split($this->body_literal, 1024 * 1024));
            $this->write_ended = false;

            foreach ($chunks as $chunk) {
                if (@fwrite($file, $chunk) === false) {
                    return false;
                }
            }

            $this->write_ended = true;

            return true;
        }

        return $this->header_block;
    }

    public function closeConnection()
    {
        $this->closed = true;
    }
}
