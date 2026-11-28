import 'package:ethos_mobile/services/mobile_chat_models.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('MobileModelOptions Flex providers', () {
    test('includes API-key and key_env providers, excluding other auth types', () {
      final options = MobileModelOptions.fromMap(<Object?, Object?>{
        'provider': 'openai',
        'model': 'gpt-4.1',
        'providers': <Object?>[
          <Object?, Object?>{
            'slug': 'openai',
            'auth_type': 'api_key',
            'models': <String>['gpt-4.1'],
          },
          <Object?, Object?>{
            'slug': 'custom_key_env',
            'auth_type': 'oauth',
            'key_env': 'ETHOS_CUSTOM_KEY',
            'models': <String>['custom-model'],
          },
          <Object?, Object?>{
            'slug': 'oauth_only',
            'auth_type': 'oauth',
            'models': <String>['oauth-model'],
          },
          <Object?, Object?>{
            'slug': 'no_auth_metadata',
            'models': <String>['unknown-model'],
          },
        ],
      });

      expect(
        options.flexProviders.map((provider) => provider.slug).toList(),
        <String>['openai', 'custom_key_env'],
      );
    });

    test('prefers the configured eligible provider, then an authenticated one', () {
      final configured = MobileModelOptions.fromMap(<Object?, Object?>{
        'provider': 'second',
        'providers': <Object?>[
          <Object?, Object?>{
            'slug': 'first',
            'auth_type': 'api_key',
            'models': <String>['first-model'],
          },
          <Object?, Object?>{
            'slug': 'second',
            'key_env': 'SECOND_KEY',
            'models': <String>['second-model'],
          },
        ],
      });
      expect(configured.preferredFlexProvider?.slug, 'second');

      final fallback = MobileModelOptions.fromMap(<Object?, Object?>{
        'provider': 'oauth_only',
        'providers': <Object?>[
          <Object?, Object?>{
            'slug': 'first',
            'auth_type': 'api_key',
            'models': <String>['first-model'],
          },
          <Object?, Object?>{
            'slug': 'connected',
            'auth_type': 'api_key',
            'authenticated': true,
            'models': <String>['connected-model'],
          },
        ],
      });
      expect(fallback.preferredFlexProvider?.slug, 'connected');
    });
  });

  test('turns the Flex beta entitlement rejection into a clear Arabic message', () {
    expect(
      mobileFlexErrorMessage(
        Exception(
          'Flex Beta requires the beta_features entitlement on the authenticated account',
        ),
      ),
      'ميزة Flex Beta غير متاحة لحسابك حاليًا. أعد تسجيل الدخول أو تواصل مع الدعم.',
    );
    expect(
      mobileFlexErrorMessage(Exception('Network unavailable')),
      'Network unavailable',
    );
    expect(
      mobileFlexErrorMessage(
        Exception('Provider rejected api-secret-value'),
        secret: 'api-secret-value',
      ),
      'Provider rejected [مخفي]',
    );
  });
}
