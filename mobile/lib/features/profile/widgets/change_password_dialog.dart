import 'package:flutter/material.dart';

import '../../home/services/user_service.dart';

/// Mengembalikan `true` bila kata sandi berhasil diganti.
class ChangePasswordDialog extends StatefulWidget {
  final UserService userService;

  const ChangePasswordDialog({super.key, required this.userService});

  @override
  State<ChangePasswordDialog> createState() => _ChangePasswordDialogState();
}

class _ChangePasswordDialogState extends State<ChangePasswordDialog> {
  final TextEditingController _current = TextEditingController();
  final TextEditingController _next = TextEditingController();

  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _current.dispose();
    _next.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_current.text.isEmpty || _next.text.length < 8) {
      setState(() => _error = 'Password baru minimal 8 karakter.');
      return;
    }

    setState(() {
      _saving = true;
      _error = null;
    });

    try {
      await widget.userService.changePassword(
        currentPassword: _current.text,
        newPassword: _next.text,
      );

      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _error = e.toString();
          _saving = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: const Text('Ganti Password'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: _current,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'Password lama'),
          ),
          TextField(
            controller: _next,
            obscureText: true,
            decoration: InputDecoration(
              labelText: 'Password baru',
              errorText: _error,
              errorMaxLines: 3,
            ),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: _saving ? null : () => Navigator.pop(context),
          child: const Text('Batal'),
        ),
        TextButton(
          onPressed: _saving ? null : _submit,
          child: Text(_saving ? 'Menyimpan...' : 'Simpan'),
        ),
      ],
    );
  }
}
