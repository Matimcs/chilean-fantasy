import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

class SupportScreen extends StatelessWidget {
  const SupportScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Soporte y ayuda')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Contacto rápido
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Contáctanos',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w800)),
                  const SizedBox(height: 6),
                  Text(
                    'Si tienes algún problema o sugerencia, escríbenos.',
                    style: TextStyle(
                        color: cs.onSurface.withValues(alpha: 0.65), fontSize: 13),
                  ),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                    icon: const Icon(Icons.email_outlined, size: 18),
                    label: const Text('Enviar correo'),
                    onPressed: () => launchUrl(Uri.parse(
                        'mailto:matiassanhueza.ms@gmail.com?subject=Fantasy League Chile - Soporte')),
                    style: FilledButton.styleFrom(
                      minimumSize: const Size.fromHeight(44),
                      shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(12)),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 20),

          // FAQ
          Text('Preguntas frecuentes',
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.w800)),
          const SizedBox(height: 12),
          const _FaqItem(
            question: '¿Cómo creo una liga?',
            answer:
                'Ve a la sección "Mis ligas" y toca el botón "Crear liga". Elige un nombre, configura las opciones y comparte el código con tus amigos.',
          ),
          const _FaqItem(
            question: '¿Cuándo se actualizan los puntos?',
            answer:
                'Los puntos se actualizan después de cada fecha de la Primera División, generalmente dentro de las 24 horas siguientes al último partido.',
          ),
          const _FaqItem(
            question: '¿Puedo cambiar mi equipo?',
            answer:
                'Sí, puedes modificar tu equipo antes del inicio de cada fecha. Una vez comenzada la jornada, los cambios quedan bloqueados.',
          ),
          const _FaqItem(
            question: '¿La app es completamente gratuita?',
            answer:
                'Sí, Fantasy League Chile es gratuita. Puede mostrar publicidad en el futuro, pero no tiene compras obligatorias.',
          ),
          const _FaqItem(
            question: '¿Cómo elimino mi cuenta?',
            answer:
                'Escríbenos a matiassanhueza.ms@gmail.com con el asunto "Eliminar cuenta" y procesaremos tu solicitud en menos de 30 días.',
          ),
          const SizedBox(height: 32),
        ],
      ),
    );
  }
}

class _FaqItem extends StatefulWidget {
  final String question;
  final String answer;
  const _FaqItem({required this.question, required this.answer});

  @override
  State<_FaqItem> createState() => _FaqItemState();
}

class _FaqItemState extends State<_FaqItem> {
  bool _expanded = false;

  @override
  Widget build(BuildContext context) {
    final cs = Theme.of(context).colorScheme;
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: () => setState(() => _expanded = !_expanded),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      widget.question,
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                  ),
                  Icon(
                    _expanded ? Icons.expand_less : Icons.expand_more,
                    color: cs.onSurface.withValues(alpha: 0.5),
                  ),
                ],
              ),
              if (_expanded) ...[
                const SizedBox(height: 10),
                Text(
                  widget.answer,
                  style: TextStyle(
                    color: cs.onSurface.withValues(alpha: 0.7),
                    height: 1.5,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}
