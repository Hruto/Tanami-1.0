import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mobile/features/garden/widgets/harvest_quality_dropdown.dart';

void main() {
  testWidgets('opens, reports the backend code and closes', (tester) async {
    String? picked;

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: StatefulBuilder(
            builder: (_, setState) => HarvestQualityDropdown(
              value: picked,
              onChanged: (value) => setState(() => picked = value),
            ),
          ),
        ),
      ),
    );

    expect(find.text('Panen Raya'), findsNothing);
    await tester.tap(find.text('Klik untuk memilih'));
    await tester.pumpAndSettle();

    for (final label in [
      'Gagal Panen',
      'Kurang Optimal',
      'Panen Normal',
      'Panen Raya',
    ]) {
      expect(find.text(label), findsOneWidget);
    }

    await tester.tap(find.text('Kurang Optimal'));
    await tester.pumpAndSettle();

    expect(picked, 'kurang_optimal');
    expect(find.text('Kurang Optimal'), findsOneWidget);
    expect(find.text('Panen Raya'), findsNothing);
  });
}
