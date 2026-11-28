import MarkdownIt from 'markdown-it';

// html: false -> raw HTML in the text is escaped, never rendered (model replies can echo user data such as
// task titles). markdown-it also refuses javascript:/data: links by default. linkify turns bare URLs into links.
const md = new MarkdownIt({ html: false, linkify: true, breaks: true });

const renderLinkOpen = md.renderer.rules.link_open ?? ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options));
md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
	tokens[idx].attrSet('target', '_blank');
	tokens[idx].attrSet('rel', 'noopener noreferrer');
	return renderLinkOpen(tokens, idx, options, env, self);
};

/** Markdown -> safe HTML for {@html}. */
export const renderMarkdown = (text: string) => md.render(text);
