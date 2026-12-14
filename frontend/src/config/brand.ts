/* eslint-disable no-restricted-syntax */
/** OneRAG 기본 브랜딩. 운영자가 지정한 로고와 이름을 지원한다. */

export type BrandLogoType = 'image' | 'svg-component' | 'text';

export interface BrandConfig {
  appName: string;
  appTitle: string;
  logo: {
    main: string;
    dark: string;
    favicon: string;
    icon192: string;
    icon512: string;
    appleTouchIcon: string;
    alt: string;
    type: BrandLogoType;
    fallback: string;
  };
  shadows: {
    default: { light: string; dark: string };
    hover: { light: string; dark: string };
    medium: { light: string; dark: string };
  };
}

export type RuntimeBrandConfig = Partial<Omit<BrandConfig, 'logo'>> & {
  logo?: Partial<BrandConfig['logo']>;
};

// 브랜드 정보
export const BRAND_CONFIG: BrandConfig = {
  // 앱 이름
  appName: 'OneRAG',
  appTitle: 'OneRAG · Build. Compare. Verify.',

  // 로고 설정
  logo: {
    main: '/chatbot.svg',
    // 다크 모드용 로고
    dark: '',
    // 파비콘
    favicon: '/chatbot.svg',
    // 다양한 크기의 아이콘
    icon192: '/icon-192x192.png',
    icon512: '/icon-512x512.png',
    // 애플 터치 아이콘
    appleTouchIcon: '/apple-touch-icon.png',
    // 로고 대체 텍스트
    alt: 'OneRAG 로고',
    // 로고 사용 방식
    type: 'image',
    // SVG 컴포넌트를 사용할 경우 폴백 이미지
    fallback: '/chatbot.svg',
  },

  // 그림자 설정 - 모노톤
  shadows: {
    default: {
      light: '0 2px 8px rgba(0, 0, 0, 0.04)',
      dark: '0 2px 8px rgba(0, 0, 0, 0.3)',
    },
    hover: {
      light: '0 4px 12px rgba(0, 0, 0, 0.08)',
      dark: '0 4px 12px rgba(0, 0, 0, 0.4)',
    },
    medium: {
      light: '0 4px 14px 0 rgba(0, 0, 0, 0.08)',
      dark: '0 4px 14px 0 rgba(0, 0, 0, 0.3)',
    },
  },
};

// 페이지별 제목 생성 헬퍼 함수
export const getPageTitle = (pageName?: string): string => {
  if (pageName) {
    return `${BRAND_CONFIG.appName} - ${pageName}`;
  }
  return BRAND_CONFIG.appName;
};

export default BRAND_CONFIG;
