import 'package:flutter_test/flutter_test.dart';
import 'package:ethos_mobile/widgets/agent_file_references.dart';

void main() {
  test('detects generated file paths in Arabic assistant text', () {
    const text = 'أنشأت الملف: `/workspace/random.txt` ويمكنك تنزيله.';
    final references = extractAgentFileReferences(text);

    expect(references, hasLength(1));
    expect(references.single.path, '/workspace/random.txt');
    expect(
      text.substring(references.single.start, references.single.end),
      '`/workspace/random.txt`',
    );
  });

  test('detects local links and relative Ethos file download links only', () {
    const text =
        '[report.pdf](outputs/report.pdf)\n[تحميل](/api/files/download?path=%2Fworkspace%2Fresult.csv)';
    final references = extractAgentFileReferences(text);

    expect(references.map((item) => item.path), [
      'outputs/report.pdf',
      '/workspace/result.csv',
    ]);
  });

  test('does not turn web links or ordinary code into file cards', () {
    const text =
        'راجع [التقرير](https://example.com/report.pdf) أو [تنزيل](https://ethos.example/api/files/download?path=%2Fworkspace%2Fprivate.txt) و `plain words`.';
    expect(extractAgentFileReferences(text), isEmpty);
  });

  test('detects every generated file reference without a fixed count cap', () {
    final paths = List.generate(30, (index) => '/workspace/output-$index.txt');
    final text = paths.map((path) => 'أنشأت الملف: `$path`').join('\n');

    final references = extractAgentFileReferences(text);

    expect(references, hasLength(paths.length));
    expect(references.map((item) => item.path), paths);
  });

  test(
    'resolves a bare filename only when assistant text describes a file',
    () {
      expect(
        extractAgentFileReferences('تم حفظ الملف random.txt').single.path,
        'random.txt',
      );
      expect(
        extractAgentFileReferences('المتغير random.txt غير مستخدم')
            .singleOrNull,
        isNull,
      );
    },
  );
}
